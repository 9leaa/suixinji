"""Select current assertions and quote supported answers, without another generation call."""

from collections import defaultdict
from dataclasses import replace
import re

from core.time_tools import beijing_now, parse_iso_datetime
from memory.fts_tokenizer import extract_query_terms, split_compound_query


SELF = ("user", "self", "owner", "用户", "我", "本人", "我自己")
_ATTRIBUTES = {
    "work_location": ("工作地点", "办公地点", "工作城市", "上班地点", "常驻", "派驻", "驻点", "驻扎", "在哪座城市工作", "在哪个城市工作", "哪里办公", "哪儿办公"),
    "residence": ("居住地", "住址", "居所", "住在", "住哪", "住过", "住所", "常住", "长住", "居住", "定居", "安家", "搬到", "搬去", "长居", "现居", "久居", "长期落脚"),
    "workplace": ("工作单位", "就职", "雇主", "供职", "任职", "在哪上班", "在哪里上班", "在哪工作", "在哪里工作", "哪家公司", "哪家单位"),
    "household_registration": ("户籍", "户口"),
}
# Read older structured fields without changing the stored claims or
# assuming an address, work city and registration are interchangeable.
_LEGACY_SLOTS = {"employer": "workplace", "residence_city": "residence", **{k: k for k in _ATTRIBUTES}}
_PREFERENCE = re.compile(r"喜欢|偏好|偏爱|讨厌|爱好|不爱|口味|习惯|忌口|倾向|不吃|爱喝|爱吃")
_OPEN = r"(?:仍然?|依然|依旧|还)有效|尚未完成|还没做完|未完成"
_ORIGINAL_DUE = re.compile(r"(?:原定|原本定|最初定|一开始定|原计划)[^，,。；;？！!?]{0,16}(?:哪天|几[月号点日]|何时|什么时间|什么时候|截止日期|期限)")
_TASK = re.compile(rf"待办|任务|做完|完成了?吗|截止|到期|取消了?吗|进度|进展|象限|Q[1-4]|阻塞|卡在|堵点|改到|改期|顺延|{_OPEN}|什么状态|还(?:要|需(?:要)?)(?:去|办|做)吗", re.I)
_ROLE = re.compile(r"职业|职务|职位|岗位|从事|做什么工作|(?:负责|主抓|主管)(?:什么|哪[项些个])|职责|分工")
# Object identifiers survive clause splitting. Dates stay local because
# a follow-up in the same sentence can ask about a different point in time.
_SELECTOR = re.compile(r"(?!q[1-4](?!\d))[a-z]+[-_]?\d+[a-z]*|(?<![月\d])(?:\d+|[零一二三四五六七八九十百]+)号"
                       r"|(?<=[\u4e00-\u9fff])[a-z](?=[\u4e00-\u9fff])")
_LITERAL_ID = re.compile(r"\d+(?:\.\d+)?(?:年|月|日|号|时|点)?")
_HISTORY = re.compile(r"过去|以前|之前|曾经|最早|原来|上一个|最初|原先")
_TIMELINE = re.compile(r"变化|变迁|历史|后来|演变|先后|历次|过程|到现在")
_DUTY_STATION = (r"(?:(?:常驻|被?派驻|驻点)(?:在|于|到)?(?:哪[里儿]?|哪座城市|哪个城市|何处)(?:工作|办公|上班)"
                 r"|(?:长年|常年|长期)?(?:常驻|被?派驻|驻扎|驻点)(?:在|于|到)?(?:哪[里儿]?|哪[座个]城市(?:区域)?|何处))")
_EMPLOYER = r"(?:在|到|去|为|给)?哪(?:一)?(?:家|所|个)[\u4e00-\u9fff]{0,5}?(?:单位|公司|企业|机构|学校|医院|所(?=里?(?:上班|工作|任职)))(?:里?(?:上班|工作|任职|就职|干活|务工))?"
_LOCATION = r"(?:哪[里儿]?|何处|哪[个座]城(?:市)?|哪个市|什么地方)"
_HOME = re.compile(r"(?:安家|[安定现长久]居|常住|长期落脚|居家落户|居住|住所|住址|居所|住|搬)(?:落脚|安家|定居|常住)?地?")
_PLACE_QUERY = re.compile(
    rf"(?:过|去|到)?(?:的?(?:城市|地方|地点|位置))?(?:是|在|位于)?"
    rf"(?:[东西南北]{{1,2}})?(?:{_LOCATION}|哪一?[座个](?:[^的，。！？]{{0,3}}城市)?)$"
)
_REGISTRATION = re.compile(r"户籍|户口|籍贯|祖籍|出生地|身份证|登记地址|落户手续")
_RELIABILITY = re.compile(r"靠谱吗|靠不靠谱|可靠吗|可信[吗么]|属实|真假|是真的吗|是否为真|得到证实|证实了吗|确定了吗|真实性")
_UNCERTAIN = re.compile(r"未经证实|尚未证实|未证实|还没(?:有)?证实|尚未确认|未经确认|纯属传闻|只是传言|(?:纯属|只是)?小道消息")


def subject_id(value):
    name = str(value or "user").strip().casefold()
    return "user" if name in SELF else name


def subject_of(card):
    return subject_id(card.payload.get("assignee" if card.memory_type == "task" else "subject"))


_PERSON_LABEL = re.compile(
    r"(?:我的?)?(同事|领导|朋友|发小|客户|同学|室友|老师|同桌|同伴|邻居|妻子|丈夫|父亲|母亲|"
    r"[堂表师学][兄哥弟姐妹]|叔叔|阿姨|[哥弟姐妹爸妈]{2})([\u4e00-\u9fff]{2,4}|[a-z]{2,24})"
)


def person_labels(name):
    """Read-only lookup for a literal relationship and name, never a fuzzy name merge."""
    base = person_name(name)
    match = _PERSON_LABEL.fullmatch(base)
    labels = {base} if base != name else set()
    if match:
        labels.update(match.groups())
    return labels


_CALLERS = r"(?:大家|家人|(?:同事|朋友|同学|队友|组员)们|[家圈队群组班]里(?:的)?人)(?:都|常)?"
_ALIAS_AFTER = (r"又名|也叫|别名|别称|昵称|绰号|外号|小名|人称|被(?:叫|称|喊)(?:作|做|为)|"
                rf"被?{_CALLERS}(?:叫|称|喊)(?:作|做|为|他|她)?")
ALIAS_MARKERS = rf"{_ALIAS_AFTER}|{_CALLERS}管"
_ALIAS_CUE = re.compile(ALIAS_MARKERS)
_NAME_WITH_ALIAS = re.compile(
    rf"([\u4e00-\u9fff·]{{2,10}})[（(](?:{_ALIAS_AFTER})(?:是|为|叫)?"
    r'[“「‘"]?([\u4e00-\u9fff]{2,4}|[a-z][a-z0-9_-]{1,23})[”」’"]?[）)]',
    re.I,
)


def person_name(label):
    """Split a literal parenthetical nickname, never arbitrary bracketed identity qualifiers."""
    match = _NAME_WITH_ALIAS.fullmatch(label)
    if match and match[1] not in SELF and match[2] not in SELF and match[1] != match[2]:
        return match[1]
    return label


def explicit_alias(owner, quote):
    """A literal naming relation, never a shared substring or a graph traversal."""
    if owner == "user" or len(owner) < 2 or re.search(r"可能|如果|不再|不是|并非|未曾|没叫|以前|过去|[?？]", quote):
        return ""
    if owner in quote.casefold():
        owner = person_name(owner)
    match = re.search(
        rf"(?:{re.escape(owner)}[（(，, ]?(?:的)?(?:{_ALIAS_AFTER})(?:是|为|叫)?|"
        rf"{_CALLERS}管{re.escape(owner)}(?:叫|喊|称作))[“「‘\"]?"
        r"([\u4e00-\u9fff]{2,4}|[a-z][a-z0-9_-]{1,23})[”」’\"]?(?=[）)，,。；;！!\s]|$)",
        quote.casefold(),
    )
    return match[1] if match and match[1] != owner and match[1] not in SELF else ""


def explicit_person(question):
    """A named person may have no cards at all. Never substitute another top-ranked name."""
    q = re.sub(r"^(?:并且|以及|且|又|另外|还有|同时|请问|你知道|还记得|请告诉我|查一下|告诉我|关于|请帮我查一下|请|现在|目前|当前|眼下|当下|之前|原来|最早|以前)+", "", question)
    q = re.sub(r"在(?:当前|这个|本)?(?:工作区|工作空间|空间|记录|对话)(?:里|中|内)", "", q)
    q = re.sub(r"^(?:只|仅|就)(?:想|需|需要)?(?:知道|确认|核对|问|查)(?:一下)?", "", q)
    q = re.sub(r"眼下|现?如今|当下|现阶段", "目前", q)
    if label := re.search(r"(?:叫作?|称作|称为|人称|喊)([\u4e00-\u9fff]{2,4})的那(?:个|位)", q):
        return subject_id(label[1])
    if label := re.search(
        r"(?:昵称|外号|绰号|(?:叫|喊|称)(?:作|做|为|呼)?的)[“「‘\"]?([\u4e00-\u9fff]{2,4}?|[a-z][a-z0-9_-]{1,23})[”」’\"]?"
        rf"(?=的|现在|目前|平时|常住|居住|住在|住哪|定居|安家|工作|任职|就职|喜欢|偏好|{_DUTY_STATION}|{_ROLE.pattern})",
        q, re.I,
    ):
        return subject_id(label[1])
    if re.match(r"^(?:供职|任职|就职|受雇|服务)(?:于|在)", q):
        return ""
    if re.search(r"(?:\d{4}年期间我(?:在|于)|哪[家个所]单位(?:雇|聘|录用)我)", q):
        return "user"
    if re.match(r"^我(?:实际|现如今|现在|如今|目前|一直|真正|长期)", q):
        return "user"
    if q.startswith(("我自己", "我本人", "我日常", "本人")):
        return "user"
    if re.match(r"^(?:我|本人)(?:的)?(?:现在|目前|当前|以前|之前|最初|最早|原来|先前|一直|出差|旅行|平时|通常|长期)", q):
        return "user"
    if re.match(r"^(?:在)?\d{4}年(?:度|[前后]|之[前后]|以[前后]|(?:\d+月)?)?我", q) or re.match(r"^我(?:在|于|搬|现在|目前|以前|原来|曾经|最早|之前|\d)", q) or re.search(
        r"我(?:最|不|更|很|比较|也|通常|一般|还|常常|会)*(?:喜欢|偏好|爱好|习惯|住在|住哪)", q
    ):
        return "user"
    if role := re.match(rf"^([\w·]{{2,4}}?)(?:现在|目前|以前|之前)(?:在[^，。？！]{{1,8}})?(?:{_ROLE.pattern})", q):
        return subject_id(role[1])
    if habitual := re.match(r"^([\u4e00-\u9fff]{2,4}?)(?:平时|通常|一般|经常)", q):
        if not re.search(r"谁|[我和与]|什么|哪里", habitual[1]):
            return subject_id(habitual[1])
    match = re.match(
        r"([\w·]{1,12}?)(?:的)?(?:现在|目前|当前|之前|原来|曾经|最早|以前|最近|平时|通常|一般|还|都|主要|常)?(?:的)?(?:搬家(?=定居|常住|居住))?"
        rf"(?:{_DUTY_STATION}|{_EMPLOYER}|住[在哪]|常[住驻]|[现长久定]居|居住|住址|住所|就职|工作(?:单位|城市|地点)|办公地点|在哪(?:里|个城市|座城市)?(?:上班|工作|办公)|供职|任职|喜欢|偏好|讨厌|爱好|口味|忌口)",
        q, re.I,
    )
    if (not match or len(re.findall(r"[\u4e00-\u9fff]", match[1])) > 4
            or re.search(r"谁|哪|什么|\d|[和与及]|^(?:在|是|有|对|还|都|最|他|她|他们|她们)$", match[1])):
        return ""
    return subject_id(re.sub(r"^我的?(?=..)", "", match[1]))


_DELIVERY_OBJECT = re.compile(r"(?:(?:寄|发|转|交|送|报)(?:送|交)?(?:给|至)|(?:发送|寄送|递交|提交|转交)[^，,；;。给]+给)$")


def named_subjects(question, cards):
    """Prefer the longest name at each occurrence, not across the whole question."""
    # A model can use a calendar event or an entire errand as the
    # grammatical subject. That is not a person or an assignee.
    names = {subject_of(c) for c in cards if not re.search(r"\d+[年月日号]|[，。；,;！!]", subject_of(c))} - {"user"}
    for c in cards:
        if c.memory_type == "semantic" and subject_of(c) != "user" and present(c):
            # A name derived from live text is a lookup hint. The database
            # still has to prove the link is unique and current in this space.
            for ev in current_view(c).evidences:
                if not _ALIAS_CUE.search(ev.quote):
                    continue
                if (label := explicit_alias(subject_of(c), ev.quote)) and label in question.casefold():
                    names.add(label)
    pattern = re.compile("|".join(map(re.escape, sorted(names, key=len, reverse=True)))) if names else None
    found = set()
    for part in _clauses(question):
        q = part.casefold()
        # In a delivery deadline/status question a recipient identifies
        # the object of the task, not its assignee. A name at the start
        # or in a separate clause is still an independent subject.
        people = set()
        if pattern:
            timed_task = re.search(r"待办|任务|截止|原定|改到|延期|推迟|提前|哪天|几号|何时|完成|取消", q)
            for match in pattern.finditer(q):
                if (timed_task and _DELIVERY_OBJECT.search(q[:match.start()])
                        and any(c.memory_type == "task" and match[0] in c.searchable_text().casefold() for c in cards)):
                    continue
                people.add(match[0])
        explicit = explicit_person(q)
        # A leading activity can be the scope of a habit. Only treat the
        # object as a topic if an actual preference is scoped to that object.
        if (not people and len(explicit) >= 4 and q.startswith(explicit)
                and re.match(r"平时|通常|一般|经常", q[len(explicit):])
                and any(c.memory_type == "preference" and explicit[-2:] in cond
                        for c in cards for cond in c.payload.get("conditions", []))):
            explicit = ""
        # In a shared predicate, one name might be absent from every hit.
        # Keep that person as a separate unanswered target. A shared event
        # ("我和…一起去了…") does not establish two such targets.
        if focus(q) in {*_ATTRIBUTES, "role", "preference"} and not re.search(r"一起|共同", q):
            parts = re.split(r"[和与、]", re.sub(r"^(?:请问|告诉我|还记得)", "", q))
            if len(parts) > 1:
                last = explicit_person(re.sub(r"分别|各自", "", parts[-1]))
                if last and all(subject_id(p) in names or p in SELF or (
                    (last in names or last == "user") and re.fullmatch(r"[\u4e00-\u9fff]{2,4}", p)
                    and not p.startswith(("我对", "我的", "关于"))
                ) for p in parts[:-1]):
                    found.update(subject_id(p) for p in parts[:-1])
                    found.add(last)
                    continue
        if re.search(r"我[和与、]|[和与、]我", q):
            people.add("user")
        elif explicit == "user" or re.match(r"^(?:请问|还记得|你知道|查一下|告诉我)?(?:我在|我于|本人|用户)", q):
            people = {"user"}
        elif explicit and (not people or any(explicit.startswith(name) and name != explicit for name in people)):
            # A short prefix alone must not turn an unknown person into a known one.
            people = {explicit}
        elif re.match(r"^(?:\d+月\d+[日号])?(?:跟|和|与)", q) and not focus(q):
            # A companion in an event is not the person whose profile is queried.
            people = {"user"}
        elif not people and re.match(r"^(?:请问|还记得|你知道|查一下|告诉我)?我", q):
            people = {"user"}
        found.update(people)
    return found


_QUESTION_WORD = re.compile(r"谁|哪|什么|几[年月日号个点]|多少|如何|怎么|是否|吗|多[长久远高大重]|何时|何处")
_DISMISSED = re.compile(r"^(?:(?:先|暂时|暂且)?(?:别|不)(?:说|管|提|谈|考虑|看)|抛开|撇开|排除)|"
                        r"(?:先|暂时|暂且)?.+(?:放在?一边|暂且搁置|先不提)$")
_ASK_AGAIN = re.compile(r"(?:顺便|另外|再|想)?(?:问|确认|核对|核实|查)(?:一下|下|一句)")
_NEW_TOPIC = re.compile(r"^(?:另外|另有|另问|还有|顺便|至于|再问|换个|以及|同时|且|除此之外)")


def answer_scope(question):
    """Drop explicitly dismissed background before retrieval, preserving genuine earlier asks."""
    start = 0
    for m in re.finditer(r"[^，,。；;！？!?\n]+[，,]", question):
        prefix = question[:m.end()]
        if _QUESTION_WORD.search(prefix) or re.search(r"[。；;！!？?\n]|告诉我|列出|帮我|提醒我", prefix):
            break
        part = m[0][:-1].strip()
        # A polite interjection between a topic and its predicate cannot
        # discard that topic (e.g. 关于某设备，查一下，温度多少).
        background = question[start:m.start()].rstrip("，, ")
        transition = _ASK_AGAIN.fullmatch(part) and (
            not background or ((re.search(r"(?:完|了|过|结束|办妥)$", background)
                                or re.match(r"^(?:刚才|刚刚|刚|已经|昨天|上周|上个月)", background))
                               and not _SELECTOR.search(background.casefold()))
        )
        if (_DISMISSED.search(part) or transition) and _QUESTION_WORD.search(question[m.end():]):
            start = m.end()
    return question[start:].lstrip()


def _clauses(question):
    chunks = []
    # A locative phrase before a comma scopes the next question. Its
    # source can be any place or document, not just a known document type.
    fragments = re.split(r"([，,。；;？！!?\n]+)", answer_scope(question))
    for i in range(0, len(fragments), 2):
        s = fragments[i]
        if (i + 2 < len(fragments) and fragments[i+1] in {"，", ","}
                and not _QUESTION_WORD.search(s)
                and not re.search(r"告诉我|列出|查找|找出|显示|帮我|提醒我|请把", s)
                and re.search(r".(?:里面|里头|之中|之内|里|中|内)\s*$", s)
                and fragments[i+2].strip() and not _NEW_TOPIC.match(fragments[i+2].lstrip())):
            fragments[i+2] = s + fragments[i+1] + fragments[i+2]
            continue
        if (re.match(r"^(?:按照|依据|根据)", s)
                and not _QUESTION_WORD.search(s)
                and s != question.rstrip("？?。")):
            continue
        # The enumeration separator also joins names. Split it only when
        # each side is a question of its own.
        parts = re.split(r"以及|[和与、]", s)
        if len(parts) > 1 and (all(focus(p) and explicit_person(p) for p in parts)
                               or all(re.search(r"哪|谁|几|什么|如何|怎么|多[少久远]", p) for p in parts)):
            chunks.extend(parts)
        else:
            chunks.append(s)
    return [s.strip() for s in chunks if s.strip()]


def recall_queries(question):
    """Keep answer clauses in the CE table even when they also contain an enumeration."""
    split = split_compound_query(question)
    clauses = _clauses(question)
    if len(clauses) > 1 and (split or all(focus(s) or re.search(r"谁|哪|几|什么|多少|如何", s) for s in clauses)):
        split = [*clauses, *split]
    return list(dict.fromkeys([question, *split]))[:7]


def focus(question):
    if _RELIABILITY.search(question):
        return ""
    if re.search(r"住(?:在)?哪(?:一)?家|出差|旅行|临时入住", question) and re.search(r"住|住宿", question):
        return ""
    if re.search(_DUTY_STATION, question):
        return "work_location"
    if re.search(_EMPLOYER, question):
        return "workplace"
    if re.search(r"搬(?:去|到)", question) and re.search(r"把.+搬|(?:我|他|她)的.{2,}搬", question):
        # The object of a move need not be the speaker's home.
        return ""
    if re.search(r"安居|居家落户", question):
        return "residence"
    for attribute, terms in _ATTRIBUTES.items():
        if any(t in question for t in terms):
            return attribute
    if (re.search(r"(?:日期|时间|时刻|公告|通告|通知|最新)(?:已|后来|又)?(?:经)?(?:改|调|推迟|提前)", question)
            and not re.search(r"待办|任务|提醒|截止|预约|原定", question)):
        return ""
    if _TASK.search(question) or asks_original_deadline(question):
        return "task"
    if _ROLE.search(question):
        return "role"
    if _PREFERENCE.search(question):
        return "preference"
    return ""


def asks_attribute_value(question, intent):
    """Only a question about the slot itself can bypass a weak CE score."""
    if intent not in _ATTRIBUTES:
        return False
    text = question.rstrip("？?。呢吗 ")
    if intent == "residence":
        # Recognize the relationship and the type of the requested value
        # independently. A place qualifier cannot license a floor, distance,
        # registration address, or an unrelated property of the city.
        if _REGISTRATION.search(text):
            return False
        return any(_PLACE_QUERY.fullmatch(text[m.end():]) for m in _HOME.finditer(text)) or bool(
            re.search(r"(?:居住地|住址|住所|居所)(?:是|在)?(?:什么)?$", text)
        )
    if intent == "work_location":
        return bool(re.search(rf"(?:{_DUTY_STATION}|在哪(?:座|个)城市工作|哪[里儿]办公|"
                              r"(?:工作地点|办公地点|工作城市|常驻工作地)(?:是|在)?(?:哪[里儿]?|何处|哪个城市|哪座城市|什么地方)?)$", text))
    if intent == "household_registration":
        return bool(re.search(rf"(?:户籍|户口本?)(?:所在地|又|还|仍然|一直|[挂留落迁在到是])*{_LOCATION}(?:没迁)?$", text))
    return bool(re.search(rf"(?:{_EMPLOYER}|(?:在哪[里儿]?|在何处)(?:上班|工作|任职)|"
                          r"(?:单位|雇主|公司)(?:的?(?:全称|名称))?(?:是|叫|为)?(?:什么|谁|哪家|哪一家|什么名字)?)$", text))


def asks_original_deadline(question):
    return bool(_ORIGINAL_DUE.search(question))


def legacy_slots(fields):
    return [name for name, field in _LEGACY_SLOTS.items() if field in fields]


def profile_attribute(card):
    if card.memory_type != "semantic":
        return None
    p = card.payload
    if p.get("predicate") in _ATTRIBUTES:
        return p["predicate"]
    legacy = _LEGACY_SLOTS.get(p.get("slot"))
    if legacy and isinstance(p.get("value"), str) and p["value"] and any(p["value"] in e.quote for e in card.evidences):
        return legacy
    return None


def matches(card, intent):
    if not intent:
        return True
    if intent == "role":
        return card.memory_type == "semantic" and bool(card.payload.get("role") or card.payload.get("occupation")
                                                        or _ROLE.search(card.searchable_text())
                                                        or re.search(r"担任|负责|主管|就任|主抓|分管", card.summary))
    if intent in _ATTRIBUTES:
        if known := profile_attribute(card):
            return known == intent
        return card.memory_type == "semantic" and (
            any(t in card.searchable_text() for t in _ATTRIBUTES[intent])
        )
    return card.memory_type == intent


def present(card, now=None, *, include_withdrawals=False):
    """Only explicit, non-expired observations may establish a current profile."""
    if card.status != "active" or not card.evidences or card.assertion_kind in {"inferred", "hypothetical", "uncertain", "question"}:
        return False
    if card.payload.get("historical_only"):
        return False
    if not include_withdrawals and (card.payload.get("retracted") or card.payload.get("withdrawn")):
        return False
    if card.payload.get("attitude") == "不确定" or card.payload.get("polarity") == "uncertain":
        return False
    now = now or beijing_now()
    start = parse_iso_datetime(str(card.payload.get("valid_from") or ""), date_end_of_day=False)
    end = parse_iso_datetime(str(card.payload.get("valid_until") or ""))
    return (not start or start <= now) and (not end or now < end)


def current_view(card):
    """Keep provenance of the current claim separate from cumulative revision links."""
    payload = {k: v for k, v in card.payload.items() if k != "previous_values"}
    sources = card.evidences
    if card.memory_type in {"semantic", "preference"} and sources:
        mid = card.scope.get("current_source_note_id")
        sources = tuple(e for e in sources if e.note_id == mid) if mid else sources[-1:]
    if card.memory_type == "task" and (refs := card.scope.get("field_sources")):
        sources = tuple(e for e in sources if e.note_id in refs.values())
    if card.memory_type == "task" and not payload.get("blockers"):
        blocker = payload.get("blocker")
        if isinstance(blocker, str) and blocker and any(blocker in e.quote for e in sources):
            payload["blockers"] = [blocker]
    current = replace(card, evidences=sources, payload=payload, scope=dict(card.scope, payload=payload))
    if current.memory_type == "semantic" and payload.get("predicate") in _ATTRIBUTES and payload.get("value"):
        # A transition quote can mention both endpoints. The current assertion
        # describes only the selected value. Keep the original quote intact.
        text = statement(current)
        current = replace(current, title=text[:80], summary=text)
    return current


def profile_slot(card):
    p = card.payload
    if card.memory_type == "preference":
        return ("preference", str(p.get("target") or card.title).casefold(), tuple(sorted(p.get("conditions") or [])))
    if field := profile_attribute(card):
        return ("semantic", field)
    if card.memory_type == "semantic" and p.get("attribute"):
        return ("attribute", str(p["attribute"]).casefold())
    if card.memory_type == "semantic" and p.get("slot") and p.get("cardinality") != "multiple" and p.get("value"):
        return ("attribute", str(p["slot"]).casefold())
    return ("key", card.memory_type, card.canonical_key or card.memory_id)


def preference_clause(payload):
    """The complete literal scope and action, with no free-form summary matching."""
    return ("".join(payload.get("conditions") or []) + (payload.get("details") or "")).strip(" ，。；,;！!")


def _daypart_overlap(before, withdrawal):
    """A blanket pause during a period can overlap a usual time-of-day routine."""
    if not before or not all(re.fullmatch(r"(?:每天|每日)?(?:清晨|早晨|早上|上午|中午|午后|下午|傍晚|晚上|夜间)", x)
                             for x in before):
        return False
    periods = withdrawal.payload.get("conditions") or []
    return (len(periods) == 1 and bool(re.fullmatch(r".+期间(?:平时|平常|日常)?", periods[0]))
            and any(re.search(r"(?:彻底|完全|一律|一概)不", e.quote) for e in withdrawal.evidences))


def profile_assertions(cards, *, same_person=False, aliases=()):
    grouped = defaultdict(list)
    withdrawals = defaultdict(list)
    preference_sources = set()
    now = beijing_now()
    for card in cards:
        card = current_view(card)
        if (card.memory_type in {"semantic", "preference"} and present(card, now, include_withdrawals=True)
                and card.payload.get("predicate") != "intention"):
            owner = None if same_person or subject_of(card) in aliases else subject_of(card)
            slot = profile_slot(card)
            grouped[(owner, slot)].append(card)
            if slot[0] == "preference":
                clause = preference_clause(card.payload)
                for e in card.evidences:
                    if clause and clause == e.quote.strip(" ，。；,;！!"):
                        preference_sources.add((owner, e.note_id, e.note_revision, clause))
            if slot[0] == "preference" and card.payload.get("withdrawn"):
                withdrawals[owner, slot[1]].append(card)
    active, conflicts = [], []
    for (owner, slot), group in grouped.items():
        locked = [c for c in group if c.user_locked]
        eligible = locked or group
        last = max(c.event_time for c in eligible)
        eligible = [c for c in eligible if c.event_time == last]
        # A later withdrawal closes the slot. Filtering it before resolving
        # precedence could revive an earlier, separately dated assertion.
        claims = {(bool(c.payload.get("retracted") or c.payload.get("withdrawn")),
                   str(c.payload.get("value") or c.payload.get("polarity") or c.summary)) for c in eligible}
        if len(claims) > 1:
            conflicts.append({"reason": "conflicting_assertions", "memory_ids": [c.memory_id for c in eligible]})
        elif present(eligible[0], now):
            # A partial withdrawal makes the broader statement unsafe as
            # a current recommendation. Keep history and unrelated scopes.
            card = eligible[0]
            if slot[0] == "preference" and not locked and any(
                w.event_time > last and (_narrower_scope(slot[2], w.payload.get("conditions") or [])
                                         or _daypart_overlap(slot[2], w))
                for w in withdrawals.get((owner, slot[1]), ())
            ):
                continue
            # Older dual runs could persist a literal copy of the preference
            # as a free-form fact. It must not bypass the scoped withdrawal.
            if (not locked and card.memory_type == "semantic" and card.payload.get("predicate") == "statement"
                    and not card.payload.get("attribute") and not card.payload.get("slot")
                    and any((owner, e.note_id, e.note_revision, e.quote.strip(" ，。；,;！!")) in preference_sources
                            and card.payload.get("value") == e.quote.strip(" ，。；,;！!") for e in card.evidences)):
                continue
            active.append(card)
    return active, conflicts


def _narrower_scope(before, after):
    def normalized(items):
        return [re.sub(r"^(?:日常|通常|平时|一般|平日)", "", item).removesuffix("时") for item in items]

    new = normalized(after)
    return bool(new) and all(
        not s or any(s == t or (len(s) >= 2 and t.endswith(s)) for t in new) for s in normalized(before)
    )


def _task_status(p):
    return "待办" if p.get("task_status") != "done" else {
        "cancelled": "已取消", "dropped": "已放弃",
    }.get(p.get("close_reason"), "已完成")


def task_statement(title, p):
    status = _task_status(p)
    due = p.get("due_at") or p.get("due_expression")
    expression = p.get("due_expression") or ""
    if due and len(due) == 10 and (part := re.search(r"(上午|下午|晚上|早上|中午)$", expression)):
        due += part[1]
    result = f"{title}（{status}）" + (f"，截止 {due}" if due else "")
    details = p.get("description", "")
    # A task may have been rescheduled. Do not repeat its original date
    # when adding context such as the meeting place or participants.
    if details and details not in result and not re.search(
        r"\d+月|\d{4}-|[今明昨后]天|周[一二三四五六日天]|(?:\d|[零一二三四五六七八九十两])[点:]", details
    ):
        result += "，" + details
    if p.get("location") and p["location"] not in result:
        result += "，地点为" + p["location"]
    if p.get("related_items") and status == "待办":
        result += "，同次安排包括" + "、".join(p["related_items"])
    if p.get("blockers") and status == "待办":
        result += "，阻塞原因是" + "、".join(p["blockers"])
    return result


def statement(card):
    """Render only values already present in the selected evidence."""
    p = card.payload
    if p.get("retracted") or p.get("withdrawn"):
        return card.summary
    if card.memory_type == "task":
        text = task_statement(card.title, p)
        if p.get("task_status") == "done" and p.get("close_reason") == "cancelled" and card.summary:
            source = card.scope.get("field_sources", {}).get("task_status")
            if any(e.note_id == source and e.quote.startswith((card.summary + "，", card.summary + ","))
                   for e in card.evidences):
                text += f"，同条记录还提到“{card.summary}”"
        return text
    if p.get("predicate") == "intention":
        return f"{card.event_time[:10]} 记录的打算为“{card.summary}”"
    if card.memory_type == "preference" and p.get("target"):
        attitude = p.get("attitude") or {"positive": "喜欢", "negative": "不喜欢", "neutral": "无所谓"}.get(p.get("polarity"))
        if attitude:
            who = "我" if subject_of(card) == "user" else p.get("subject")
            when = "、".join(p.get("conditions") or [])
            except_for = "、".join(p.get("exceptions") or [])
            result = (f"{when}，" if when else "") + f"{who}{attitude}{p['target']}"
            if except_for:
                result += "，" + (except_for if re.search(r"例外|除外|除非", except_for) else "例外为" + except_for)
            detail = (p.get("details") or "").strip(" ，。！？；,;!?")
            if detail and detail not in result and p["target"] not in detail:
                for e in card.evidences:
                    if p["target"] not in e.quote:
                        continue
                    # Include a separate instruction verbatim. A fragment
                    # inside the same clause is meaningful only in context.
                    clauses = re.split(r"[，。；,;\n]", e.quote)
                    if detail in clauses:
                        result += "，" + detail
                        break
                    clause = next((s for s in clauses if detail in s and p["target"] in s), "")
                    if clause and not re.search(r"不再|曾经|以前|过去", clause):
                        return f"{who}的偏好记录为“{clause}”"
            return result
    if card.memory_type == "semantic" and p.get("predicate") in _ATTRIBUTES and p.get("value"):
        who = "我" if subject_of(card) == "user" else p.get("subject")
        result = f"{who}的{_ATTRIBUTES[p['predicate']][0]}是{p['value']}"
        role = p.get("role") or p.get("occupation")
        if role and role not in result:
            result += f"，职业为{role}"
        elif p["predicate"] == "workplace":
            # A short, current clause can give both the employer and the
            # person's duties. Never copy an adjacent or superseded claim.
            for e in card.evidences:
                clause = e.quote.strip(" ，。！？；,;!?")
                if re.fullmatch(
                    rf"(?:{re.escape(str(who))}|[我他她])?(?:现在|目前)?在{re.escape(str(p['value']))}"
                    r"(?:负责|主管|从事|搞|担任|主持|管理|带领)[^，。！？；,;!?\n]{2,40}", clause
                ) and not re.search(r"过去|曾经|之前|不再|已离|改为|[原曾拟]任", clause):
                    return f"{who}{clause}" if clause.startswith("在") else clause
        return result
    return card.summary or card.title


def _timeline(card, versions, query):
    entries = []
    for version in versions:
        if version["memory_id"] != card.memory_id or not version["evidences"]:
            continue
        v = replace(card, summary=version["summary"], title=version["title"], payload=version["payload"])
        nid = version["source_note_id"] or version["evidences"][-1]["note_id"]
        if version["change_reason"].startswith("Historical backfill"):
            # The version snapshot still represents the newer truth. Only the
            # arriving quote describes the old observation.
            quote = next((e["quote"] for e in version["evidences"] if e["note_id"] == nid), "")
            if not quote:
                continue
            entry = (version["source_time"], quote, nid)
        else:
            entry = (version["event_time"], statement(v), nid)
        if not any(old[:2] == entry[:2] for old in entries):
            entries.append(entry)
    entries.sort(key=lambda row: row[0])
    years = re.findall(r"(?:19|20)\d{2}(?=年)", query)
    if years:
        if re.search(r"\d{4}年(?:以前|之前|前)", query):
            return [e for e in entries if e[0][:4] < years[0]][-1:]
        # An assertion remains in force until the next change. A year
        # wholly between two changes belongs to the preceding assertion.
        if len(years) == 2 and re.search(r"年?\s*(?:至|到|—|～|-)\s*\d{4}年", query):
            return [e for e in entries if years[0] <= e[0][:4] <= years[1]]
        matching = [e for e in entries if e[0][:4] in years]
        if matching or len(years) > 1:
            return matching
        return [e for e in entries if e[0][:4] < years[0]][-1:]
    if _TIMELINE.search(query):
        if entries and _HISTORY.search(query) and str(card.payload.get("value") or " ") in query:
            return entries[:-1]
        return entries
    if _HISTORY.search(query):
        past = entries[:-1]
        return past[:1] if re.search(r"最早|最初", query) else past[-1:]
    return entries[-1:]


def _specific_terms(question, subjects):
    q = question.casefold()
    q = re.sub(r"^(?:另外|此外|再问|还有|顺便问(?:一下)?|至于)+|(?:准备|计划|打算)?(?:怎么|如何)(?:办|处理|安排)?", " ", q)
    for name in subjects:
        if name != "user":
            q = q.replace(name, " ")
    q = re.sub(r"(?:且)?由?自己负责|负责人|负责的|正式|还有|卡在哪里|阻塞项|请问|请告诉我|还记得|告诉我|我自己|我|本人|用户|现在|目前|之前|以前|最早|曾经|原来|一般|通常|最近|"
               r"有没有|有哪些|怎么样|多少|什么|哪[个里儿些种家]|如何|什么时候|分别|跟|[的了吗呢是在哪里有]", " ", q)
    q = _PREFERENCE.sub(" ", _TASK.sub(" ", q))
    q = re.sub(r"(?:未|还没|已)?完成|取消|清单|列出|剩余|待处理|还要做|分别|还有|已做完|列一下|当前|"
               r"这[项个]|[何什]时|卡[哪在]|阻塞项|状态", " ", q)
    return set(extract_query_terms(q))


_DETAIL_FIELDS = (
    (r"调(?:入|到|去|至|往|职|动|岗|任)", r"调(?:入|到|去|至|往|职|动|岗|任)"),
    (r"楼层|几楼|第几层|[一二三四五六七八九十\d]+楼", r"楼层|[一二三四五六七八九十\d]+(?:楼|层)"),
    (r"门牌|几号楼", r"门牌|[一二三四五六七八九十\d]+号"),
    (r"房间号|几号房", r"房间号|\d+(?:房|室)"),
    (r"小区|社区|街道|行政村|单元", None),
    (r"功率|瓦数", r"\d+(?:\.\d+)?\s*(?:[kKmM]?[wW]\b|[千万毫]?瓦)"),
    (r"电压", r"\d+(?:\.\d+)?\s*(?:[kmK]?[vV]\b|[千毫]?伏)"),
    (r"净重|毛重|重量", r"\d+(?:\.\d+)?\s*(?:[kKmM]?[gG]\b|千克|克|吨|斤)"),
)


def _has_details(question, text):
    """Check the rendered value, including the requested historical version."""
    for title in re.findall(r"《([^》]+)》", question):
        if title not in text:
            return False
    if re.search(r"哪一?天|几月几[号日]|日期是", question) and not re.search(
        r"\d+(?:[-/]\d+|[月日号])|[零一二三四五六七八九十]+月|每月[初一二三四五六七八九十]+[日号]|[昨今明后]天|[周星期][一二三四五六日天]", text
    ):
        return False
    if any(k not in text and not (k in {"户口", "户籍"} and re.search(r"户籍|户口", text))
           for k in _REGISTRATION.findall(question)):
        return False
    for field, value in _DETAIL_FIELDS:
        for term in re.findall(field, question):
            if not re.search(value or term, text):
                return False
    if re.search(r"多少钱|多少元|价格|价钱|[单总售原]价|花费多少|金额|额度|(?:经费|预算).{0,4}多少", question) and not re.search(
        r"[\d零一二两三四五六七八九十百千万]+(?:\.\d+)?\s*(?:元|块|美元|欧元|日元|人民币)|[¥￥$]\s*\d", text
    ):
        return False
    identifiers = r"(?:发票|保修卡|保单|订单|运单|合同|证件|账户|账|卡|票)编?号(?:码)?|编号|序列号|单号|号码|年份|型号|邮编|邮政编码|手机号|邮箱"
    for key in re.findall(identifiers, question):
        # A label in an object name or an action ("给样品编号") is not
        # a request for the value of that identifier.
        if key == "编号" and not re.search(r"编号(?:是|为|叫)?(?:多少|什么|几|哪个|哪一个|[?？]|$)", question):
            continue
        if not re.search(key + r"(?:是|为|叫)?[：:\s]*[a-zA-Z0-9零一二三四五六七八九]", text):
            return False
    return True


def compatible(card, question, subjects, score, *, historical=False):
    intent = focus(question)
    if not matches(card, intent):
        return False
    # A top-ranking profile slot is not proof of identity. A forgotten
    # nickname or a missing subject must not select the nearest person.
    if not subjects and intent in {*_ATTRIBUTES, "role"} and not re.search(r"谁|哪[位个]人", question):
        return False
    if card.payload.get("predicate") == "intention" and not re.search(r"打算|计划|安排|准备|想要|意向", question):
        negative = re.search(r"(?:还没|未曾|尚未|从未)([^，,。！？；;!?\n]+)", card.summary)
        if not negative or not re.search(r"是否|有没有|了?吗|过没", question):
            return False
        action = re.sub(r"^(?:有|开始|正式|实际)*", "", negative[1]).split("也")[0]
        if not (len(action) >= 2 and (action in question or action.replace("过", "") in question.replace("过", ""))):
            return False
    if card.memory_type == "task":
        if re.search(_OPEN, question) and card.payload.get("task_status") != "todo":
            return False
        if re.search(r"阻塞|卡在|受阻|什么障碍", question) and not card.payload.get("blockers"):
            return False
    if intent == "role" and re.search(r"兼任|兼职|考证|取得资格|持证", question):
        if not re.search(r"兼任|兼职|考证|取得资格|持证", statement(card)):
            return False
    if card.payload.get("predicate") == "residence" and re.search(r"住(?:在)?哪(?:一)?家|临时入住", question):
        return False
    if card.payload.get("predicate") == "residence" and re.search(
        r"(?:定居|安家|常住|居住|现居|住在)(?:的)?(?:城市|地方|地区|地点|小区|街道)(?:的|里|有|离|附近)", question
    ):
        # The city is a qualifier of a different requested property.
        return False
    if not historical and not _has_details(question, statement(card)):
        return False
    if intent in _ATTRIBUTES or intent == "role":
        return True
    # A shared relation (e.g. an award or a restriction) is not evidence
    # for a different category. A non-literal answer needs semantic support
    # for this particular clause. Historical quotes cannot supply the category.
    category = re.search(r"哪(?:一)?(?:种|类|款|家|本|座)([\u4e00-\u9fff]{2})", question)
    if category and category[1] not in statement(card) and not any(category[1] in e.quote for e in card.evidences):
        # A high score on the relationship (e.g. 'is allergic to') cannot
        # classify a substance. Generic requests can still quote the list.
        if re.search(r"过敏|禁忌|不耐受", question) and category[1] not in {"东西", "物质", "食物", "食材", "食品"}:
            return False
        if (score or 0) < .28:
            return False
    specific = _specific_terms(question, subjects)
    content = " ".join([card.searchable_text(), statement(card), *(e.quote for e in card.evidences)]).casefold()
    if card.payload.get("predicate") == "intention" and len(specific) >= 3:
        # Generic planning words alone cannot identify a named object.
        objects = specific - {"打算", "筹划", "计划", "准备", "将来", "意向", "明年", "以后"}
        if objects and not any(t in content for t in objects):
            return False
    if not specific:
        return bool(intent or subjects or (score or 0) >= 0.72)
    return any(term in content for term in specific) or (score or 0) >= 0.72


def answer_targets(question, cards, subjects, multiple):
    """Require support per distinct question and per explicitly named person."""
    pieces = _clauses(question) if multiple else []
    # Follow-up clauses such as “有哪些变化” describe the same timeline,
    # not a second, unrelated fact to be filled by the next ranked card.
    if pieces and len(subjects) <= 1 and _TIMELINE.search(question):
        facets = {focus(s) for s in pieces if focus(s)}
        if len(facets) == 1 and all(focus(s) or _TIMELINE.search(s) for s in pieces):
            pieces = []
    # The next clause can refer back to a person. A person first named
    # in a later question cannot identify the subject of an earlier one.
    previous = set() if pieces else subjects
    for text in pieces or [question]:
        names = named_subjects(text, cards) if pieces else subjects
        if names:
            previous = names
        topics = [text]
        if (joint := re.search(r"分别|各自|各是|各有|这[两三四\d]项", text)) and (
            focus(text) == "task" or (re.search(r"结果|状态|进展", text[joint.end():])
                                      and any(c.memory_type == "task" for c in cards))
        ):
            items = re.split(r"以及|和|与|、", text[:joint.start()])
            # Do not split a shared predicate into tasks named after people.
            if len(items) > 1 and all(_specific_terms(t, names) for t in items):
                topics = [t if focus(t) else t + "任务" for t in items]
        if "user" in names and len(names) > 1 and not focus(text) and not re.search(r"分别|各自", text):
            # A shared event has one narrator. Do not demand a separate
            # duplicate episode for each participant named in its quote.
            previous = {"user"}
        for topic in topics:
            for person in sorted(previous or {""}):
                yield topic, {person} if person else set()


def _covered_followup(text, kind, fields, rendered):
    """Return None for a new topic. A missing field must not be borrowed from a different item."""
    if kind == "task":
        if re.fullmatch(r"(?:现在|当下|还|具体|有什么|有哪些|被什么|受限于什么|这件事)*(?:阻塞|堵点|卡点|卡在|缺什么|什么障碍)(?:项|在哪里|哪里|什么|原因|了|呢)*", text):
            return any(b in rendered for b in fields.get("blockers", []))
        if re.fullmatch(r"(?:具体|现在|原定|到底|是)*(?:哪天|何时|什么时间|什么时候|几点)(?:几点)?", text):
            due = fields.get("due_at") or ""
            return bool(due and due in rendered and ("几点" not in text or "T" in due))
        if re.fullmatch(r"(?:具体|要|需要|是)*(?:做什么|什么内容|办什么)(?:项目|事|事情)?", text):
            return True  # Both task lists and single results always include the title.
        if re.fullmatch(r"(?:现在|已经|后来|最后|目前)*(?:.{1,4}完|完成|办好|取消|搞定|结束)了?吗", text):
            return any(t in rendered for t in ("待办", "已完成", "已放弃", "已取消"))
    if kind == "episodic" and re.search(r"结果|反响|成绩|名次|第几|收获|结局|获奖|成效", text):
        outcome = fields.get("outcome")
        return True if outcome and outcome in rendered else None
    if kind == "preference" and re.search(r"忌讳|忌口|注意|例外|如何|怎么|不[能要]|除外", text):
        return True if any(x in rendered for x in fields.get("exceptions", [])) else None
    if kind == "semantic" and focus(text) == "role":
        # A historical role must be established by the rendered historical
        # statement, never by the latest version's payload.
        return True if re.search(r"担任|就任|职业|职务|负责|岗位|职位", rendered) else None
    if kind == "semantic" and fields.get("predicate") == "intention" and re.fullmatch(
        r"(?:目前|现在|之后|后来)?(?:关于)?(?:那里|这件事|那件事|此事)?(?:有|是)?什么(?:计划|安排|打算)", text
    ):
        return True
    if re.fullmatch(r"(?:分别|各自|都)?(?:名字叫什[么麼]|叫什么名字|叫什么|名字是什么)", text):
        return bool(re.search(r"叫|名字|名为", rendered))
    if re.fullmatch(r"在?(?:什么|哪[个里])?(?:时间)?(?:地点|位置)(?:[是在]?(?:什么|哪里|哪儿))?", text):
        return bool((fields.get("location") and fields["location"] in rendered)
                    or re.search(r"(?:在|去|到|前往).{2,}", rendered))
    return None


def reliability_question(text):
    return bool(_RELIABILITY.search(text))


def _dietary_limits(text, people, cards):
    """Pair a restriction with its stated cause, never infer a food category."""
    if (not re.search(r"避开|避免|忌口|禁忌|不能吃|不[要能]放|需要注意", text)
            or re.search(r"哪(?:类|种|一)|[是否]能|可以吃|能不能", text)):
        return []
    relevant = [c for c in cards if c.memory_type == "semantic" and (not people or subject_of(c) in people)]
    matches = []
    for reason in relevant:
        if not re.search(r"过敏|不耐受", reason.summary) or re.search(r"不过敏|没有|未曾|并非", reason.summary):
            continue
        target = reason.payload.get("value")
        if not isinstance(target, str) or len(target) < 2 or target not in reason.summary:
            continue
        for limit in relevant:
            if subject_of(reason) != subject_of(limit) or target not in limit.summary:
                continue
            if not re.search(r"(?:不能|不要|禁止|避免|别|禁忌)(?:再|加入|添加)?(?:加|放|掺|含|吃|喝|食用)", limit.summary):
                continue
            if not re.search(r"饮食|吃饭|进食|点餐|用餐|食物|食材", text):
                terms = _specific_terms(re.split(r"避开|避免|忌口|禁忌|不能吃|不[要能]放|需要注意", text)[0], people)
                if not any(t in limit.summary for t in terms):
                    continue
            if any(a.note_id == b.note_id and target in a.quote and target in b.quote
                   for a in reason.evidences for b in limit.evidences):
                matches.extend((reason, limit))
    return matches


def qualified_source(question, notes):
    """Confirm only the source's uncertainty label. Never assert the proposition itself."""
    topic = re.split(r"(?:的)?(?:消息|传闻|传言|说法)|这(?:件)?事|" + _RELIABILITY.pattern, question)[0]
    topic = re.sub(r"^(?:请问|听说过|听说|关于)+", "", topic).strip(" ，,")
    if len(topic) < 4:
        return None
    times = re.compile(r"(?:[上本下今明去](?:半年|年|月|周|季度?)|\d+[年月日号])")
    when = times.findall(topic)
    subject = times.sub("", topic)
    if len(subject) < 4:
        return None
    matches = []
    for note in notes:
        for clause in re.split(r"[。！？!?；;\n]|\[REDACTED\]", note.visible_content()):
            label = _UNCERTAIN.search(clause)
            if not label or re.search(r"并非|不能说|不是|后来证实|已经证实|已获确认", clause):
                continue
            # Time and modality can move without changing the subject or
            # polarity. Keep the actual claim intact, not just two keywords.
            statement = clause[:label.start()]
            clean = re.sub(r"可能[要会]?|或许会|也许会|预计将", "", times.sub("", statement))
            # A short intervening intention can qualify the same claim,
            # e.g. a planned expansion followed by a named construction.
            # Both literal halves must remain intact, in a single clause.
            linked = any(re.search(re.escape(subject[:i]) + r"(?:拟|要|计划|将)[\u4e00-\u9fff]{0,3}"
                                   + re.escape(subject[i:]), clean)
                         for i in range(3, len(subject) - 1)) if len(subject) <= 48 else False
            if ((topic in statement or ((subject in clean or linked) and all(t in statement for t in when)))
                    and not re.search(r"不|取消|未曾|暂停|停止|并非|改为|没有|另建", clean)):
                matches.append((note, clause, label[0]))
    return matches[0] if len(matches) == 1 else None


def _explicit_replacement(card, question, old_terms):
    """A question about what replaced a withdrawn item needs a linked replacement."""
    if card.memory_type != "preference" or not re.search(r"改[吃喝用穿坐去乘选为成]|换成|替代|代替", question):
        return False
    target = card.payload.get("target")
    if not target or card.payload.get("withdrawn"):
        return False
    for source in card.evidences:
        change = re.search(r"(?:改[吃喝用穿坐去乘选为成]|换成|改为|改成)(?:[^，。！？；;、和或不没他她]{1,5}的)?"
                           + re.escape(target), source.quote)
        if change:
            before = re.split(r"[。；;！？!?\n]", source.quote[:change.start()])[-1].casefold()
            if re.search(r"不再|戒掉|放弃|停用|换掉|不[吃喝用穿坐].+了", before) and all(t in before for t in old_terms):
                return True
    return False


def replacement_ids(question, people, cards):
    """Prefer an explicit switch over a high-scoring repeat of the abandoned choice."""
    if not re.search(r"改[吃喝用穿坐去乘选为成]|换成|替代|代替", question):
        return set()
    old = defaultdict(set)
    choices = []
    for card in cards:
        if card.memory_type != "preference" or (people and subject_of(card) not in people):
            continue
        c = current_view(card)
        target = c.payload.get("target")
        if not target or not present(c, include_withdrawals=True):
            continue
        if c.payload.get("withdrawn") and target.casefold() in question.casefold():
            for ev in c.evidences:
                if target in ev.quote:
                    old[subject_of(c), ev.note_id, ev.note_revision].add(target.casefold())
        elif not c.payload.get("withdrawn") and c.payload.get("polarity") != "negative":
            choices.append(c)
    return {c.memory_id for c in choices for ev in c.evidences
            if (terms := old.get((subject_of(c), ev.note_id, ev.note_revision)))
            and _explicit_replacement(replace(c, evidences=(ev,)), question, terms)}


def _selectors(question, part):
    """Carry a preceding topic identifier forward, never backward across independent questions."""
    own = set(_SELECTOR.findall(part.casefold()))
    if own:
        return own
    sentences = [s for s in re.split(r"[。！？!?；;\n]", answer_scope(question)) if part in s]
    if len(sentences) == 1 and sentences[0].count(part) == 1:
        before = sentences[0].partition(part)[0]
        if _NEW_TOPIC.match(part) or (_QUESTION_WORD.search(before) and explicit_person(part)
                                       and not re.match(r"^(?:它|该|其|这个|那个|上述|同一)", part)):
            return set()
        # A follow-up without a named subject may be a second property
        # of that object. Keep its ID even after another question word.
        scope = re.split(r"[，,]\s*(?:另外|另问|至于|顺便|换个话题)", before)[-1]
        references = set(_SELECTOR.findall(scope.casefold()))
        if len(references) <= 1:
            return references
        # A source and an object can each have an identifier. Preserve
        # both from the nearest identified clause, not IDs from earlier
        # questions about other objects.
        for previous in reversed(_clauses(scope.rstrip("，, "))):
            if ids := set(_SELECTOR.findall(previous.casefold())):
                return ids
    return set()


_CALENDAR_DAY = re.compile(r"(?:(\d{4})年)?(\d{1,2})月(\d{1,2})[日号]")


def _dated_record(question, note, selectors):
    """A note date can qualify a uniquely named record, never override a date in its text."""
    dates = list(_CALENDAR_DAY.finditer(question))
    if not selectors or len(dates) != 1 or re.search(
        r"\d+(?:[年月日号]|[-/]\d+)|[昨明前后]天|[上下本]周|[去明]年|上个月|下个月", note.visible_content()
    ):
        return ""
    d = dates[0]
    when = parse_iso_datetime(note.event_time)
    if (when and (not d[1] or int(d[1]) == when.year)
            and (int(d[2]), int(d[3])) == (when.month, when.day)):
        return d[0]
    return ""


def _narrative_source(question, people, raw_hits, selectors=()):
    """One unambiguous, literal span of an unstructured observation, never a profile or state."""
    if not raw_hits or focus(question) or _HISTORY.search(question) or _TIMELINE.search(question):
        return None
    if re.search(r"是否|有没有|吗[?？]?$|靠谱吗|真实|属实|过敏|禁忌|忌口|应该|能否", question):
        return None
    terms = {t for t in _specific_terms(question, people) if len(t) >= 2}
    if not terms:
        return None
    # Exact reference numbers and time qualifiers distinguish otherwise
    # near-identical stories. A CE score alone cannot select the right one.
    identifiers = set(_LITERAL_ID.findall(question.casefold()))
    selectors = selectors or _selectors(question, question)
    spans = {}
    for hit in raw_hits:
        score = dict(hit.clause_scores).get(question) if hit.clause_scores else hit.rerank_score
        for span in re.split(r"[。！？!?；;\n]", hit.note.visible_content()):
            span = span.strip()
            if not span or len(span) > 240 or "[REDACTED]" in span or _UNCERTAIN.search(span):
                continue
            if re.search(r"可能|也许|据说|听说|如果|假如|假设|并非|没有|不是|未曾|更正|误记|作废", span):
                continue
            if any(word not in question for word in re.findall(r"打算|计划|准备|预计", span)):
                continue
            if not _has_details(question, span) or any(p != "user" and p not in span for p in people):
                continue
            value = span.casefold()
            if selectors and not selectors.issubset(_SELECTOR.findall(value)):
                continue
            day = _dated_record(question, hit.note, selectors) if identifiers and "月" in question else ""
            if identifiers and not identifiers.issubset(_LITERAL_ID.findall(value + " " + day)):
                continue
            required = terms if not day else {t for t in _specific_terms(question.replace(day, ""), people) if len(t) >= 2}
            count = sum(t in value for t in required)
            if count < len(required) and ((score or 0.) < .80 or count < 3 or count * 2 < len(required)):
                continue
            if count >= 2:
                spans[span] = hit.note
    if len(spans) == 1:
        return next(iter(spans.items()))
    return None


def task_status_question(text):
    """A yes/no status lookup must search open and closed cards alike."""
    if re.search(r"列出|列一下|哪些|哪几|清单里|列表中", text):
        return False
    return bool(re.search(r"(?:完成|做完|取消|办好|搞定|办完|结束|有效)(?:了?吗|了?没(?:有)?|了?么)"
                          r"|(?:是否|有没有)(?:已经|已|还|仍然)?(?:完成|做完|取消|办好|有效)"
                          r"|(?:什么|啥)(?:状态|进展|结果)", text))


_ASK_VALID = re.compile(r"还(?:能|可以|可)(?:继续|正常)?(?:使用|用|生效)|是否(?:仍然?|还)?有效|过期了?吗")
_VALIDITY_RESULT = re.compile(r"过期|作废|有效|失效|到期|届满|续费|续期|注销|(?:能|可以|无法)(?:继续|正常)?使用")


def _joined_status(question, people, cards, notes):
    """Reconnect an exact object and a detached status from the same live sentence."""
    parts = defaultdict(list)
    for c in cards:
        if (c.memory_type != "episodic" or not present(c) or (people and subject_of(c) not in people)):
            continue
        for e in c.evidences:
            note = notes.get(e.note_id)
            if note and note.revision == e.note_revision and e.quote:
                parts[(e.note_id, subject_of(c))].append((c.memory_id, e.quote))
    linked = []
    for (nid, _), fragments in parts.items():
        raw = notes[nid].visible_content()
        for first, name in fragments:
            if len(name) < 3 or name not in question or raw.count(name) != 1:
                continue
            for second, suffix in fragments:
                if (first == second or not re.fullmatch(
                    r"[\d年月日号一二三四五六七八九十上中下旬本今去昨前天周个就]*已(?:经)?(?:正式)?"
                    r"(?:过期|作废|失效|到期|届满|注销)+(?:了)?[。；;！!]?", suffix
                )):
                    continue
                whole = name + suffix
                if whole in raw and raw.rstrip("。；;！! ").endswith(whole.rstrip("。；;！! ")):
                    linked.append((whole, nid, first, second))
    return linked[0] if len(linked) == 1 else None


def _original_deadline(initial):
    """Use the verified first version only, including old cards with time in the description."""
    from memory.anchored_extraction import explicit_task_schedule

    payload = initial["payload"]
    if (payload.get("due_at") or payload.get("due_expression") or payload.get("period_expression")
            or payload.get("instance") or not initial.get("source_time") or len(initial["evidences"]) != 1):
        return payload.get("due_at")
    schedule = explicit_task_schedule(payload.get("description") or "", initial["evidences"][0]["quote"],
                                      initial["source_time"])
    return schedule and schedule["due_at"]


def _compared_tasks(question, hits, subjects):
    """Resolve two explicitly named alternatives separately. Never rank a tie away."""
    from memory.anchored_extraction import covers_target

    unit = re.search(r"哪(?:一)?([\u4e00-\u9fff]).{0,5}(?:取消|保留|有效|完成|待办)", question)
    if not unit:
        return []
    group = re.split(r"(?:的)?(?:这)?两" + re.escape(unit[1]), question, maxsplit=1)
    labels = re.split(r"和|与|、", group[0])
    if (len(group) != 2 or len(labels) != 2 or min(map(len, labels)) < 2
            or re.search(r"另外|此外|[。！？!?].+", group[1])):
        return []
    shared = re.sub(r"(?:安排|任务|待办|计划|预约)$", "", re.split(r"[，,？?]", group[1])[0])
    choices = [h.card for h in hits if h.card.memory_type == "task" and h.card.evidences
               and (not subjects or subject_of(h.card) in subjects)]
    pair = []
    for label in labels:
        matches = []
        for card in choices:
            line = task_statement(card.title, card.payload)
            if label not in line:
                continue
            if not shared or any(label in s and covers_target(shared, s)
                                 for s in [line, *(e.quote for e in card.evidences)]):
                matches.append(card)
        if len(matches) != 1 or matches[0] in pair:
            return []
        pair.extend(matches)
    return pair


def compose_answer(question, hits, versions, tasks, *, history, subjects, multiple, raw_notes=(), task_list=False, targets=None,
                   same_person=False, qualified_notes=(), profile_peers=(), source_notes=None):
    """Return text and only the IDs actually supporting it. A miss has no citations."""
    parts, mids, nids, unanswered = [], [], [], 0
    previous = None
    quotes = []
    if hits or tasks or qualified_notes or raw_notes:
        if not history and (pair := _compared_tasks(question, hits, subjects)):
            return "。".join(statement(c) for c in pair), {
                "memory_ids": [c.memory_id for c in pair],
                "note_ids": list(dict.fromkeys(e.note_id for c in pair for e in c.evidences)),
            }, 0
        by_id = {h.card.memory_id: h.card for h in hits}
        current, _ = profile_assertions([*by_id.values(), *profile_peers], aliases=subjects if same_person else ())
        # Lower-ranked claims can invalidate a result, never supply
        # uncited answer text or bypass the caller's retrieval limit.
        current = [c for c in current if c.memory_id in by_id]
        active = {c.memory_id for c in current}
        if targets is None:
            targets = answer_targets(question, list(by_id.values()), subjects, multiple)
        targets = list(targets)
        # A single story may include a time qualifier and several questions.
        # Match it as a whole before trying each question independently.
        if (len(targets) > 1 and not history and not task_list and all(
                not focus(t) and not reliability_question(t) for t, _ in targets)
                and _narrative_source(question, subjects, raw_notes)):
            targets = [(question, subjects)]
        # A shared predicate may name multiple tasks even without a split
        # recall query. Its single score cannot stand in for each task.
        multiple = multiple or len(targets) > 1
        for text, people in targets:
            if reliability_question(text):
                previous = None
                if selected := qualified_source(text, qualified_notes):
                    note, quote, label = selected
                    parts.append(f"原记录标注为“{label}”，不能据此确认")
                    nids.append(note.note_id)
                    quotes.append(dict(note_id=note.note_id, note_revision=note.revision, quote=quote))
                else:
                    unanswered += 1
                continue
            if limits := _dietary_limits(text, people, current):
                for c in limits:
                    parts.append(statement(c))
                    mids.append(c.memory_id)
                    nids.extend(e.note_id for e in c.evidences)
                previous = None
                continue
            temporal = history and (not multiple or asks_original_deadline(text) or _HISTORY.search(text) or _TIMELINE.search(text)
                                    or re.search(r"(?:19|20)\d{2}年", text))
            selectors = _selectors(question, text)
            check_validity = not temporal and _ASK_VALID.search(text) and focus(text) != "task"
            if check_validity and source_notes and not selectors:
                joined = _joined_status(text, people, by_id.values(), source_notes)
                if joined:
                    span, note_id, first, second = joined
                    parts.append(span)
                    mids.extend((first, second))
                    nids.append(note_id)
                    previous = None
                    continue
            if not history and (source := _narrative_source(text, people, raw_notes, selectors)):
                span, note = source
                day = _dated_record(text, note, selectors) if "月" in text else ""
                parts.append(f"{day}的记录写着“{span}”" if day else span)
                nids.append(note.note_id)
                quotes.append(dict(note_id=note.note_id, note_revision=note.revision, quote=span))
                previous = None
                continue
            terms = _specific_terms(text, people)
            # Do not substitute a tangentially related active record when
            # the named object appears only in expired or withdrawn evidence.
            inactive_terms = set()
            if not temporal and not focus(text):
                for c in by_id.values():
                    if (c.memory_type in ("semantic", "preference") and c.memory_id not in active
                            and (not people or subject_of(c) in people) and not present(c)):
                        value = str(c.payload.get("value") or c.payload.get("target") or "").casefold()
                        inactive_terms.update(t for t in terms if len(t) >= 2 and t in value)
            if previous and not temporal and (not people or previous[0] in people) and not named_subjects(text, by_id.values()):
                covered = _covered_followup(text, previous[1], previous[2], parts[-1])
                if covered is not None:
                    unanswered += int(not covered)
                    continue
            previous = None
            if (task_list and not task_status_question(text)
                    and re.search(r"待办|任务|象限|Q[1-4]|仍然有效", text, re.I)
                    and (not terms or re.search(r"未完成|待处理|列出|(?:待办|任务)清单|有哪些|仍然有效", text))):
                before = len(mids)
                for task in tasks:
                    p = task["payload"]
                    if people and subject_id(p.get("assignee")) not in people:
                        continue
                    line = task_statement(task["title"], p)
                    if selectors and not selectors.issubset(_SELECTOR.findall(line.casefold())):
                        continue
                    if terms and not any(t in line.casefold() for t in terms):
                        continue
                    if not task.get("evidences"):
                        continue
                    parts.append(line)
                    mids.append(task["memory_id"])
                    nids.extend(ev["note_id"] for ev in task["evidences"])
                    previous = (subject_id(p.get("assignee")), "task", p)
                if len(mids) - before != 1:
                    previous = None
                unanswered += int(len(mids) == before)
                continue
            list_traits = focus(text) == "preference" and re.search(r"哪些|什么偏好|有什么|都喜欢", text)
            found = False
            candidates = hits
            if multiple:
                # The CE score is a maximum across all clauses. Restore
                # per-clause relevance before choosing among those hits.
                candidates = sorted(hits, key=lambda h: (
                    sum(term in statement(h.card).casefold() for term in terms),
                    dict(h.clause_scores).get(text, 0.),
                ), reverse=True)
            replacements = set() if temporal else replacement_ids(text, people, [*by_id.values(), *profile_peers])
            if replacements:
                candidates = [h for h in candidates if h.card.memory_id in replacements]
            for h in candidates:
                card = current_view(h.card)
                if people and subject_of(card) not in people:
                    continue
                score = dict(h.clause_scores).get(text) if multiple else h.rerank_score
                use_versions = temporal and card.memory_type in ("semantic", "preference", "task")
                if not card.evidences:
                    continue
                if check_validity and not _VALIDITY_RESULT.search(statement(card)):
                    continue
                if selectors and not any(selectors.issubset(_SELECTOR.findall(e.quote.casefold())) for e in card.evidences):
                    continue
                if (len(inactive_terms) >= 2 and len([t for t in inactive_terms if t in statement(card).casefold()]) < 2
                        and not _explicit_replacement(card, text, inactive_terms)):
                    continue
                lines = _timeline(card, versions, text) if use_versions and not asks_original_deadline(text) else []
                if not compatible(card, text, people, score, historical=use_versions):
                    # The current summary may no longer mention the old
                    # occupation or action. Require topical overlap with
                    # the selected period itself, never just the year.
                    informative = _specific_terms(re.sub(r"\d{4}年?|期间|之前|以前|最早", "", text), people)
                    if (not lines or focus(text) or not any(
                        len({t for t in informative if len(t) >= 2 and t in msg.casefold()}) >= 2
                        for _, msg, _ in lines
                    )):
                        continue
                if asks_original_deadline(text):
                    # A completion report cannot establish a deadline. Require
                    # the first live version, even if newer versions have dates.
                    initial = next((v for v in versions if v["memory_id"] == card.memory_id
                                    and v.get("version") == 1 and v["evidences"]), None)
                    due = initial and _original_deadline(initial)
                    if not due or ("几点" in text and "T" not in due):
                        # Missing precision on the selected task is not a
                        # reason to answer with a less relevant task's date.
                        break
                    current_task = current_view(card)
                    if not current_task.evidences:
                        continue
                    latest = current_task.payload.get("due_at")
                    line = f"{initial['title']}原定截止 {due[:16].replace('T', ' ')}"
                    if not _has_details(text, line):
                        break
                    if latest and latest != due:
                        line += f"，后改至 {latest[:16].replace('T', ' ')}"
                    parts.append(line + f"，当前{_task_status(current_task.payload)}")
                    nids.extend(e["note_id"] for e in initial["evidences"])
                    nids.extend(e.note_id for e in current_task.evidences)
                elif use_versions:
                    lines = [line for line in lines if _has_details(text, line[1])]
                    if not lines:
                        continue
                    parts.extend(f"{when[:10]} {msg}" for when, msg, _ in lines)
                    nids.extend(nid for _, _, nid in lines)
                else:
                    if (card.memory_type in ("semantic", "preference") and card.payload.get("predicate") != "intention"
                            and card.memory_id not in active):
                        continue
                    if not temporal and not present(card):
                        continue
                    parts.append(statement(card))
                    nids.extend(e.note_id for e in card.evidences)
                found = True
                mids.append(card.memory_id)
                if not list_traits:
                    break
            if found and not list_traits:
                previous = (subject_of(card), card.memory_type, card.payload)
            unanswered += int(not found)
    if parts and unanswered:
        parts.append(f"另有{unanswered}项缺少可核实的记录")
    return "。".join(dict.fromkeys(s.rstrip("。") for s in parts if s)), {
        "memory_ids": list(dict.fromkeys(mids)), "note_ids": list(dict.fromkeys(nids)),
        **({"source_quotes": quotes} if quotes else {}),
    }, unanswered
