"""Exercise erasure with ordinary synthetic data in a new loopback test space.

Only the two notes created here are ever passed to /forget. Replaying the
probe against an LLM-backed test API incurs extraction charges. This is a
supplement to the frozen lifecycle tests and does not affect their scores.
"""

import argparse
import json
from time import monotonic, sleep
from uuid import uuid4

import httpx


def run(port):
    sid = "erasure_test_" + uuid4().hex[:16]
    old, latest, other = "松浦新区", "晴屿新区", "迷迭香面包"
    results = {}
    with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=30) as api:
        if not api.get("/health").raise_for_status().json().get("distributed"):
            raise RuntimeError("use a distributed loopback test API")

        def get(path, **params):
            return api.get("/api/" + path, params=dict(space_id=sid, **params)).raise_for_status().json()

        def write(i, content):
            event = api.post("/api/notes", json=dict(space_id=sid, idempotency_key=f"write-{i}",
                             content=content, event_time=f"2026-04-0{i}T12:00:00+08:00")).raise_for_status().json()
            deadline = monotonic() + 120
            while monotonic() < deadline:
                state = get("writes/" + event["inbox_id"])["status"]
                if state == "completed":
                    return event["note_id"]
                if state in {"failed", "superseded", "pending_review"}:
                    raise RuntimeError(f"write {i} was {state}")
                sleep(.5)
            raise TimeoutError(f"write {i}")

        def erase(nid, span="", space=sid):
            return api.post(f"/api/notes/{nid}/forget", json=dict(space_id=space, span_to_forget=span))

        def check_current(stage, expected, source=None, revision=None):
            response = get("ask", q="我目前住在哪里？")
            refs = response["answer_citations"]["sources"]
            if expected:
                results[stage] = (response.get("has_sufficient_evidence") is True and expected in response["answer"]
                                  and bool(refs) and all(r["note_id"] == source and r["note_revision"] == revision
                                                         and expected in r["quote"] for r in refs))
            else:
                results[stage] = not response["has_sufficient_evidence"] and not refs

        def no_residue(stage, erased):
            views = [get("profile"), get("overview"), get("traces"), get("tasks", task_status="all"),
                     get("notes/by-date", start_inclusive="2025-01-01", end_exclusive="2030-01-01"),
                     get("ask", q="我最早住哪里？后来有哪些变化？"), get("ask", q="我喜欢什么面包？")]
            for mid in mids:
                r = api.get(f"/api/memories/{mid}/history", params={"space_id": sid})
                if r.status_code not in (403, 404):
                    views.append(r.raise_for_status().json())
            blob = json.dumps(views, ensure_ascii=False)
            results[stage] = all(word not in blob for word in erased)

        first = write(1, f"我住在{old}。我喜欢{other}。")
        check_current("original", old, first, 1)
        second = write(2, f"我已经搬到{latest}。")
        mids = [m["memory_id"] for m in get("overview")["memories"]]
        check_current("changed", latest, second, 1)
        results["cross_space_denied"] = erase(second, space=sid+"_other").status_code in (403, 404)
        results["invalid_span_denied"] = erase(first, "不存在的短语").status_code in (404, 422)
        check_current("after_denied", latest, second, 1)
        erase(second).raise_for_status()
        check_current("restore_prior", old, first, 1)
        no_residue("whole_removal", [latest])
        rev = erase(first, old).raise_for_status().json()["revision"]
        check_current("redacted_unanswerable", "")
        no_residue("partial_removal", [latest, old])
        a = get("ask", q="我喜欢什么面包？")
        refs = a["answer_citations"]["sources"]
        results["sibling_rebound"] = (other in get("profile")["summary"] and other in a["answer"] and bool(refs)
                                      and all(r["note_id"] == first and r["note_revision"] == rev
                                              and other in r["quote"] for r in refs))
        erased = erase(first).raise_for_status().json()
        again = erase(first).raise_for_status().json()
        results["repeat_idempotent"] = again["revision"] == erased["revision"] and not again["forgotten_memory_ids"]
        no_residue("last_removal", [latest, old, other])
        results["empty_profile"] = not get("profile")["items"]
        return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    result = run(p.parse_args().port)
    print(json.dumps(dict(checks=result, passed=sum(result.values()), total=len(result))))
    if not all(result.values()):
        raise SystemExit(1)
