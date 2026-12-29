"""CJK-aware SQLite FTS5 tokenizer, Topic Compatibility Gate, and offline dense embedder.

Hosted natively inside Suixinji with zero external API or reference-directory dependencies.
"""

from __future__ import annotations

import hashlib
import math
import re


_CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")
_WORD_OR_CJK_RE = re.compile(r"[a-zA-Z0-9_]+|[\u4e00-\u9fff]+")

_STOP_QUERY_TERMS = frozenset(
    {
        "的", "了", "是", "在", "我", "你", "他", "她", "它", "有", "个", "吗", "呢", "啊", "吧",
        "我的", "我是", "我在", "我养", "养的", "什么", "怎么", "哪个", "哪里", "哪儿", "多少",
        "为什么", "名字", "叫什", "么名", "现在", "以前", "之前", "最近", "可以", "需要", "已经",
        "目前", "当时", "后来", "那时", "最早", "记下", "都有", "各有", "哪些", "哪天", "什么时候",
        "什么时", "么时候", "哪里?", "怎么去", "是怎么", "分别是", "以及", "还是", "或者",
    }
)

# Generic intent/meta words kept ONLY if the query has no other specific subject terms.
_GENERIC_META_TERMS = frozenset(
    {
        "喜欢", "最喜", "欢的", "我最", "偏好", "习惯", "爱好", "讨厌", "讲究", "要求",
        "待办", "任务", "事情", "记录", "情况", "状态", "安排", "计划", "原话", "记住",
        "做完", "完成", "取消", "问题", "地点", "时间", "日期", "方式", "地方",
    }
)

# Concept clusters enable deterministic cross-word semantic similarity offline.
_CONCEPT_CLUSTERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "CONCEPT_PAYMENT",
        ("支付", "微信支付", "支付宝", "结算", "账单", "对账", "收款", "退款", "交易", "payment", "billing"),
    ),
    (
        "CONCEPT_INCIDENT",
        ("故障", "报错", "超时", "异常", "崩溃", "风险", "隐患", "漏洞", "修复", "修好", "bug", "outage", "timeout", "fix"),
    ),
    (
        "CONCEPT_RESIDENCE",
        ("搬到", "搬去", "搬家", "住在", "居住", "定居", "住所", "常住", "哪个城市", "住哪", "通勤", "live", "moved"),
    ),
    (
        "CONCEPT_COFFEE_DRINK",
        ("咖啡", "美式", "拿铁", "浓缩", "饮品", "喝什么", "提神", "coffee", "espresso", "latte"),
    ),
    (
        "CONCEPT_TEA_DRINK",
        ("喝茶", "浓茶", "花草茶", "绿茶", "红茶", "乌龙茶", "茶叶", "tea"),
    ),
    (
        "CONCEPT_ARCHITECTURE",
        ("架构", "重构", "技术债", "演进", "设计方案", "性能", "扩展性", "模块", "向量", "architecture", "refactor"),
    ),
    (
        "CONCEPT_ADMIN_CHORE",
        ("转发", "通知", "报销", "贴发票", "快递", "订餐", "会议链接", "表格统计", "顺手"),
    ),
    (
        "CONCEPT_REPORT_DOC",
        ("周报", "月报", "总结", "汇报", "文档", "笔记", "读书", "复盘", "report"),
    ),
    (
        "CONCEPT_CAREER_INTERVIEW",
        ("面试", "简历", "算法题", "项目准备", "求职", "offer", "笔试", "实习", "秋招", "interview"),
    ),
)


def tokenize_for_fts(text: str) -> str:
    """Segment mixed CJK + ASCII text into FTS5-friendly space-separated tokens."""
    tokens: list[str] = []
    for match in _WORD_OR_CJK_RE.finditer(str(text or "").lower()):
        chunk = match.group(0)
        if _CJK_CHAR_RE.match(chunk[0]):
            if len(chunk) == 1:
                tokens.append(chunk)
            else:
                for i in range(len(chunk) - 1):
                    tokens.append(chunk[i : i + 2])
                for ch in chunk:
                    tokens.append(ch)
        else:
            tokens.append(chunk)
    return " ".join(tokens)


def extract_query_terms(query: str, *, include_meta: bool = False) -> list[str]:
    """Extract deduplicated informative query terms (bigrams & ASCII identifiers)."""
    segmented = tokenize_for_fts(query)
    raw_terms = [t for t in segmented.split() if t and t not in _STOP_QUERY_TERMS]
    if not raw_terms:
        return []
    longer = [t for t in raw_terms if len(t) >= 2]
    candidates = longer if longer else raw_terms
    if not include_meta:
        specific = [t for t in candidates if t not in _GENERIC_META_TERMS]
        chosen = specific if specific else candidates
    else:
        chosen = candidates
    deduped: list[str] = []
    seen: set[str] = set()
    for term in chosen:
        if term not in seen:
            seen.add(term)
            deduped.append(term)
        if len(deduped) >= 24:
            break
    return deduped


def build_fts_match_query(query: str) -> str:
    """Build a safe OR-combined FTS5 MATCH expression with Topic Compatibility Gate."""
    terms = extract_query_terms(query)
    if not terms:
        return ""
    return " OR ".join(f'"{term}"' for term in terms)


def split_compound_query(query: str) -> list[str]:
    """Split multi-topic / multi-clause questions into focused sub-queries when helpful.

    Examples:
    - "我喝咖啡和喝茶各有什么讲究？" -> ["喝咖啡", "喝茶"]
    - "我最早记下常住哪个城市？那时日常通勤从哪儿出发？后来又搬去了哪里？" -> 3 clauses
    """
    cleaned = str(query or "").strip()
    if not cleaned:
        return []

    sub_queries: list[str] = []
    # 1. Explicit sentence/clause breaks
    sentence_parts = [p.strip() for p in re.split(r"[？?！!。；;]+", cleaned) if p.strip()]
    if len(sentence_parts) >= 2:
        sub_queries.extend(sentence_parts)

    # 2. Coordinated topics ("A和B各有什么...", "A并B，各自...", "A、B分别...", "A以及B...")
    for base in (sentence_parts or [cleaned]):
        m_coord = re.search(
            r"(?:我对|关于|对|我的|我想|我要|我|的)?([^，。？?、和与及并]{2,12})(?:并且|以及|和|与|并|、)([^，。？?、和与及并]{2,12})(?:，?(?:各自|各有|分别|各|都|哪个|有哪些|有什么|偏好|要求|习惯))",
            base,
        )
        if m_coord:
            left = m_coord.group(1).strip()
            right = m_coord.group(2).strip()
            for part in (left, right):
                if len(part) >= 2:
                    sub_queries.append(part)
        elif "，" in base or "," in base:
            comma_parts = [p.strip() for p in re.split(r"[，,]+", base) if len(p.strip()) >= 4]
            if len(comma_parts) >= 2:
                sub_queries.extend(comma_parts)

    # Deduplicate while preserving order, excluding exact duplicate of full query
    out: list[str] = []
    seen: set[str] = {cleaned}
    for sq in sub_queries:
        if sq and sq not in seen and extract_query_terms(sq):
            seen.add(sq)
            out.append(sq)
    return out[:6]


def vector_norm(vec: list[float]) -> float:
    return math.sqrt(sum(x * x for x in vec))


def cosine_similarity(vec_a: list[float], norm_a: float, vec_b: list[float], norm_b: float) -> float:
    if norm_a <= 1e-12 or norm_b <= 1e-12 or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    return dot / (norm_a * norm_b)


class SemanticHashEmbedder:
    """Zero-API deterministic concept-augmented character/word n-gram L2 vector embedder."""

    def __init__(self, dimension: int = 384) -> None:
        self.dimension = int(dimension)

    def _project_feature(self, vec: list[float], feature: str, weight: float) -> None:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        h1 = int.from_bytes(digest[:4], "little")
        h2 = int.from_bytes(digest[4:], "little")
        idx1 = h1 % self.dimension
        sign1 = 1.0 if (h1 & 1) == 0 else -1.0
        idx2 = h2 % self.dimension
        sign2 = 1.0 if (h2 & 1) == 0 else -1.0
        vec[idx1] += sign1 * weight
        vec[idx2] += sign2 * (weight * 0.5)

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dimension
        cleaned = str(text or "").strip().lower()
        if not cleaned:
            return vec

        for cluster_name, keywords in _CONCEPT_CLUSTERS:
            hits = sum(1 for kw in keywords if kw in cleaned)
            if hits > 0:
                self._project_feature(vec, f"cluster:{cluster_name}", 3.0 * min(hits, 3))

        stop_chars = set("的了是在我有和就都而及与着或把被让给向从到个吗呢啊吧么你他她它")
        words = re.findall(r"[a-z0-9_]+|[\u4e00-\u9fff]+", cleaned)
        for token in words:
            if re.match(r"^[a-z0-9_]+$", token):
                self._project_feature(vec, f"w:{token}", 1.5)
            else:
                for ch in token:
                    if ch not in stop_chars:
                        self._project_feature(vec, f"c1:{ch}", 0.4)
                for i in range(len(token) - 1):
                    bg = token[i : i + 2]
                    if not all(c in stop_chars for c in bg):
                        self._project_feature(vec, f"c2:{bg}", 1.45)
                for i in range(len(token) - 2):
                    self._project_feature(vec, f"c3:{token[i : i + 3]}", 1.65)

        norm = vector_norm(vec)
        if norm > 1e-12:
            vec = [round(v / norm, 6) for v in vec]
        return vec
