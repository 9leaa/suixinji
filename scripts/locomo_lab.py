"""One disposable M8 + LoCoMo lab. Run via python -m scripts.locomo_lab from memory-eval."""
import argparse
from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
import os
import secrets
import signal
import socket
import subprocess
import sys
import time

from dotenv import dotenv_values
import httpx
import redis
from sqlalchemy import create_engine, text

ROOT = Path(__file__).resolve().parents[1]
TEST_PROFILE = ROOT.parent / "server" / "environments" / "test" / ".env"
MODEL_BASE = "https://dashscope.aliyuncs.com/compatible-mode/v1"


def provider():
    """Keep other test settings, notably database and Redis addresses, out of the lab."""
    key = os.getenv("DASHSCOPE_API_KEY")
    if not key:
        cfg = dotenv_values(TEST_PROFILE, interpolate=False)
        if (cfg.get("EMBEDDING_BASE_URL") or "").rstrip("/") != MODEL_BASE:
            raise SystemExit("Expected the local test DashScope profile or DASHSCOPE_API_KEY")
        key = cfg.get("DASHSCOPE_API_KEY")
    if not key:
        raise SystemExit("Missing test DashScope key")
    return dict(MEMORY_LLM_BASE_URL=MODEL_BASE, MEMORY_LLM_MODEL="qwen-plus", MEMORY_LLM_API_KEY=key)


def loopback_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def container(stack, env, image, port, *args, **extra):
    cid = subprocess.check_output([
        "docker", "run", "-d", "--pull", "never", "--rm", "-p", f"127.0.0.1::{port}",
        *(flag for name in extra for flag in ("-e", name)), image, *args,
    ], env={**env, **extra}, text=True).strip()
    stack.callback(subprocess.run, ["docker", "stop", cid], env=env, stdout=subprocess.DEVNULL)
    addr = subprocess.check_output(["docker", "port", cid, str(port)], env=env, text=True)
    return cid, int(addr.strip().rsplit(":", 1)[1])


def check_jobs(jobs):
    for role, proc in jobs.items():
        if proc.poll() is not None:
            raise RuntimeError(f"Lab process exited: {role}")


def wait_ready(check, jobs):
    for _ in range(100):
        check_jobs(jobs)
        if check():
            return
        time.sleep(.3)
    raise TimeoutError("Lab service did not become ready")


def serving(client, url):
    try:
        return client.get(url + "/health", timeout=3).is_success
    except httpx.HTTPError:
        return False


def evidence_metrics(rows):
    # The upstream runner assigns 1.0 to empty gold sets. Keep its report intact.
    answerable = [r for r in rows if r["category"] != 5]
    annotated = [r for r in answerable if r["gold_evidence"]]
    metrics = {"answerable": len(answerable), "annotated": len(annotated),
               "excluded_orig_idx": [r["orig_idx"] for r in answerable if not r["gold_evidence"]]}
    for key in ("turn_recall@5", "turn_recall@10", "session_recall@5", "session_recall@10"):
        metrics[key] = sum(r[key] for r in annotated) / len(annotated) if annotated else None
    return metrics


def audit(engine, results):
    """Preserve full-space counts before removing the disposable DB. /overview caps cards at 80."""
    conv, = json.loads(results.read_text())["conversations"]
    with engine.connect() as conn:
        def query(sql):
            return conn.execute(text(sql), {"sid": conv["space_id"]})

        totals = query("""
            SELECT count(DISTINCT n.id) AS notes, count(DISTINCT e.note_id) AS indexed_notes,
                   count(DISTINCT n.id) FILTER (WHERE m.id IS NOT NULL) AS notes_linked_to_active_cards
            FROM notes n LEFT JOIN note_embeddings e ON e.note_id=n.id AND e.model='BAAI/bge-m3'
            LEFT JOIN memory_sources s ON s.note_id=n.id
            LEFT JOIN memories m ON m.id=s.memory_id AND m.space_id=:sid AND m.status='active'
            WHERE n.space_id=:sid
        """).mappings().one()
        types = query("""SELECT memory_type, count(*) FROM memories
                         WHERE space_id=:sid AND status='active' GROUP BY memory_type""")
        cards = dict(types.all())
        indexed = query("""SELECT count(DISTINCT m.id) FROM memories m JOIN memory_vectors v ON v.memory_id=m.id
                           WHERE m.space_id=:sid AND m.status='active' AND v.status='ready'
                           AND v.model='BAAI/bge-m3'""").scalar_one()
        events = query("""SELECT phase, review_reason, count(*) AS n FROM write_events
                          WHERE space_id=:sid GROUP BY phase, review_reason ORDER BY phase, review_reason""")
        states = [dict(row) for row in events.mappings()]
    src = ROOT / "eval" / "external" / "locomo"
    files = [src / "locomo10.json", src / "run_locomo_m8_e2e.py", results]
    return {"space_id": conv["space_id"], "write_events": states, **totals,
            "active_cards": sum(cards.values()), "active_by_type": cards, "indexed_cards": indexed,
            "overview_cards": conv["ingestion"]["active_memory_cards"],
            "annotated_recall": evidence_metrics(conv["qa_details"]),
            "sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files}}


def run(stack, index, score, replay_indices=None, mode="agent"):
    auth = provider()
    env = {k: os.environ[k] for k in ("HOME", "PATH", "LANG", "TMPDIR", "SSH_AUTH_SOCK") if k in os.environ}
    docker_host = subprocess.check_output(["docker", "context", "inspect", "-f", "{{.Endpoints.docker.Host}}"],
                                          env=env, text=True)
    if not docker_host.startswith("unix://"):
        raise SystemExit("Local Docker context required")
    jobs = {}

    def launch(role, cmd, **cfg):
        proc = subprocess.Popen(cmd, env={**env, **cfg}, cwd=ROOT, start_new_session=True)
        stack.callback(stop, proc)
        jobs[role] = proc

    client = stack.enter_context(httpx.Client(trust_env=False, timeout=25))
    port = loopback_port()
    neural = f"http://127.0.0.1:{port}"
    launch("406", ["ssh", "-N", "-T", "-S", "none", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10",
                   "-o", "ExitOnForwardFailure=yes", "-o", "ServerAliveInterval=20",
                   "-L", f"127.0.0.1:{port}:127.0.0.1:18081", "406-public"])
    wait_ready(lambda: serving(client, neural), jobs)
    emb = client.post(neural + "/embed", json=dict(texts=["probe"], is_query=True, lang="en")).raise_for_status().json()
    ce = client.post(neural + "/rerank", json=dict(query="probe", documents=["probe"])).raise_for_status().json()
    if (emb.get("model") != "BAAI/bge-m3" or len(emb["vectors"][0]) != 1024
            or ce.get("model") != "BAAI/bge-reranker-v2-m3" or len(ce["scores"]) != 1):
        raise RuntimeError("Unexpected neural model or dimensions")

    password = secrets.token_urlsafe(24)
    pg_id, pg = container(stack, env, "pgvector/pgvector:0.8.5-pg16-trixie", 5432,
                   POSTGRES_USER="memory", POSTGRES_DB="locomo", POSTGRES_PASSWORD=password)
    _, cache = container(stack, env, "redis:8-alpine", 6379, "redis-server", "--save", "", "--appendonly", "no")
    db = f"postgresql+psycopg://memory:{password}@127.0.0.1:{pg}/locomo"
    engine = create_engine(db)
    stack.callback(engine.dispose)
    rc = redis.Redis(host="127.0.0.1", port=cache, socket_connect_timeout=2)
    stack.callback(rc.close)

    def storage_ready():
        from sqlalchemy.exc import OperationalError
        try:
            with engine.connect() as conn:
                return conn.scalar(text("select 1")) == 1 and rc.ping()
        except (OperationalError, redis.ConnectionError):
            return False

    wait_ready(storage_ready, jobs)
    tag = "locomo_" + secrets.token_hex(5)
    env.update(DATABASE_URL=db, REDIS_URL=f"redis://127.0.0.1:{cache}/0", TRACETODO_EVAL_PG_URL=db,
               TRACETODO_DISTRIBUTED="1", STORAGE_BACKEND="postgres", COORDINATION_BACKEND="redis",
               TASK_QUEUE_BACKEND="redis_streams", SUIXINJI_ENV=tag, SUIXINJI_ENV_FILE=os.devnull,
               TRACETODO_EMBED_URL=neural, TRACETODO_RERANK_URL=neural,
               WRITE_EXTRACT_MODE="dual_v3", SUIXINJI_LLM_TIMEOUT_SECONDS="45",
               SUIXINJI_MEMORY_EXTRACTION_LLM_TIMEOUT_SECONDS="45", SUIXINJI_LLM_CONCURRENCY_LIMIT="4",
               PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(ROOT))
    py = [sys.executable, "-m"]
    if replay_indices:
        from eval.external.locomo.m9_replay import replay
        sid = "locomo_e2e_m817__conv-26"
        with (ROOT / "eval/results/locomo_8596900632/m817_conv26.dump").open("rb") as dump:
            subprocess.run(["docker","exec","-i",pg_id,"pg_restore","-U","memory","-d","locomo",
                            "--no-owner","--no-acl","--exit-on-error"],stdin=dump,env=env,check=True)
        with engine.connect() as conn:
            if conn.scalar(text("SELECT count(*) FROM notes WHERE space_id=:s"),{"s":sid}) != 75:
                raise RuntimeError("Unexpected snapshot")
        token = secrets.token_urlsafe(32)
        cfg = dict(M9_OWNER_TOKEN=token, M9_SPACE_ID=sid, M9_MODE=mode)
        api_port = loopback_port()
        owner = f"http://127.0.0.1:{api_port}"
        launch("agent", [*py,"uvicorn","apps.merged_eval_api:app","--host","127.0.0.1","--port",str(api_port),
                         "--no-access-log"], **cfg, **auth)
        wait_ready(lambda: serving(client,owner),jobs)
        gate_port = loopback_port()
        gateway = f"http://127.0.0.1:{gate_port}"
        launch("gateway", [*py,"uvicorn","apps.space_gateway:app","--host","127.0.0.1","--port",str(gate_port),
                           "--no-access-log"], **cfg, WRITE_SHARDS="0-255="+owner)
        wait_ready(lambda: serving(client,gateway),jobs)
        path = ROOT / "docs/reports/m9-agent" / f"{tag}_{mode}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        print("Service results:",path,flush=True)
        rows = replay(gateway,token,sid,replay_indices,path)
        if any(r["http_status"]!=200 for r in rows):
            raise SystemExit("Incomplete service replay")
        return
    subprocess.run([*py, "alembic", "upgrade", "head"], env=env, cwd=ROOT, check=True)
    api_port = loopback_port()
    url = f"http://127.0.0.1:{api_port}"
    launch("api", [*py, "uvicorn", "apps.merged_eval_api:app", "--host", "127.0.0.1",
                   "--port", str(api_port), "--no-access-log"])
    for role in ("relay", "embed", "extract", "commit"):
        cfg = dict(WRITE_LLM="1", **auth) if role in ("extract", "commit") else {}
        launch(role, [*py, "apps.write_worker", role], **cfg)
    wait_ready(lambda: serving(client, url), jobs)
    health = client.get(url + "/health").raise_for_status().json()
    # Distributed workers bind lazily. The API reports pending until the first query.
    if not health["distributed"] or health["embed_model"] != emb["model"] or health["rerank_model"] != ce["model"]:
        raise RuntimeError("Expected distributed API configured with the probed 406 models")
    print("Local M8, PG, Redis, 406 embedding and CE ready. Test provider configured.", flush=True)
    if not score:
        print("Check only. No Qwen request or benchmark writes.")
        return

    out = ROOT / "docs" / "reports" / "external-locomo" / tag
    out.mkdir(parents=True)
    print(f"New evaluation directory: {out}", flush=True)
    launch("pilot", [*py, "eval.external.locomo.run_locomo_m8_e2e", "--base-url", url,
                     "--space-prefix", tag, "--require-distributed", "--conv-indices", str(index),
                     "--turns-per-note", "6", "--qa-limit", "50", "--top-k", "10",
                     "--qa-model", "qwen-plus", "--judge-model", "qwen-plus",
                     "--output", str(out / "results.json"), "--markdown", str(out / "report.md")], **auth)
    pilot = jobs.pop("pilot")
    while pilot.poll() is None:
        try:
            pilot.wait(30)
        except subprocess.TimeoutExpired:
            check_jobs(jobs)
            with engine.connect() as conn:
                counts = dict(conn.execute(text("SELECT phase,count(*) FROM write_events GROUP BY phase")).all())
            print("Write states:", counts, flush=True)
    if pilot.returncode:
        raise SystemExit(pilot.returncode)
    summary = audit(engine, out / "results.json")
    summary["health_after_qa"] = client.get(url + "/health").raise_for_status().json()
    (out / "audit.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n")


def terminate(signum, frame):
    raise SystemExit(128 + signum)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--check", action="store_true", help="Check dependencies without paid model calls")
    modes.add_argument("--run", action="store_true", help="Send one public conversation to Qwen Plus and score 50 questions")
    modes.add_argument("--replay-m9", nargs="+", type=int, choices=range(199), metavar="INDEX",
                       help="Paid service replay of specified zero-based conv-26 questions from local snapshot")
    parser.add_argument("--mode", choices=["agent","single","clues"],default="agent")
    parser.add_argument("--conv-index", type=int, choices=range(10), default=0)
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, terminate)
    with ExitStack() as stack:
        run(stack, args.conv_index, args.run, args.replay_m9, args.mode)
