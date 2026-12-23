"""Local topic retrieval and an opt-in, fixed-query MedlinePlus search adapter."""

import html
import logging
import re
import threading
import time
from collections import deque
from datetime import date
from functools import lru_cache
from urllib.parse import urlsplit
from xml.etree import ElementTree

import httpx
from pydantic import BaseModel, ConfigDict, Field

from . import routing, settings

ROOT = settings.ROOT / "knowledge"
ASK = re.compile("图解|示意图|视频|动画|教程|图片|图文|配图|演示|看图|来张图|给.*图|有图|插图|短片")
NO = re.compile(
    "只要文字|纯文字|只用文字|只想看文字|(?:不想|不要|不用|无需|别|不需要|不看).{0,8}(?:图|视频|动画|演示|短片)"
)
FOLLOW = re.compile(
    r"^(?:(?:我|请|能|给|发|来|想|看|再|有|可以|个|一下|一张|一个|相关的|呢|吗|吧|么|换|成|的|[ ，,。？?])|图解|图片|视频|动画|短片|教程|示意图|演示|图)+$"
)
log = logging.getLogger(__name__)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Topic(Strict):
    id: str = Field(pattern="^[a-z0-9_-]{1,40}$")
    title: str = Field(min_length=2, max_length=45)
    terms: list[str] = Field(min_length=1)
    actions: list[str] = Field(min_length=1)
    steps: list[tuple[str, str]] = Field(min_length=3, max_length=3)
    query: str = Field(pattern="^[A-Za-z ]{3,60}$")
    relevant: list[str] = Field(min_length=1)
    url: str = Field(pattern=r"^https://[a-z0-9.-]+/")
    source: str
    enabled: bool
    revision: int = Field(ge=1)
    reviewBy: date

    image: str | None = None
    video: str | None = None

    def base(self):
        return f"{self.id}-v{self.revision}"


class Policy(Strict):
    minimum: float = Field(ge=0, le=1)
    requested: float = Field(ge=0, le=1)
    margin: float = Field(ge=0, le=1)


class Catalog(Strict):
    version: int = Field(ge=1, le=1)
    policy: Policy
    topics: list[Topic]


def load():
    file = ROOT / "catalog.json"
    stat = file.stat()
    return _catalog(file, stat.st_mtime_ns, stat.st_size)


@lru_cache(maxsize=4)
def _catalog(file, stamp, size):
    data = Catalog.model_validate_json(file.read_text(encoding="utf-8-sig"))
    ids = set()
    for t in data.topics:
        if (
            t.id in ids
            or len(set(t.terms)) != len(t.terms)
            or not t.source.strip()
            or any(
                not v.strip()
                for v in [*t.terms, *t.actions, *t.relevant, *[v for step in t.steps for v in step]]
            )
        ):
            raise ValueError("invalid topic " + t.id)
        ids.add(t.id)
    return data


def path(t, kind):
    from .governance import asset

    ext = ".png" if kind == "image" else ".webm"
    name = getattr(t, kind)
    if name is None:
        return ROOT / (t.base() + ext)
    if re.fullmatch(r"[a-f0-9]{32}" + re.escape(ext), name):
        return asset(name)
    if re.fullmatch(r"[a-z0-9_-]{1,40}-v[0-9]+" + re.escape(ext), name):
        return ROOT / name
    return None


def active(t):
    return (
        t.enabled
        and t.reviewBy >= date.today()
        and all(getattr(t, k) == "" or (path(t, k) and path(t, k).is_file()) for k in ("image", "video"))
    )


def candidates():
    try:
        data = load()
        from . import governance

        return data.policy, governance.topics(data.topics)
    except (ValueError, OSError):
        log.warning("knowledge.catalog invalid")
        return None, []


def available():
    policy, topics = candidates()
    return policy, [t for t in topics if active(t)]


@lru_cache(maxsize=4096)
def synonyms(terms):
    return re.compile("|".join(re.escape(term) for term in sorted(terms, key=len, reverse=True)))


def rank(text, turns):
    text = re.sub(r"\s+", "", text)
    policy, topics = candidates()
    if (
        not topics
        or NO.search(text)
        or routing.intent(text)
        or re.search("挂号|哪个科|转导诊|挂什么科|按图诊断|确诊|开药", text)
    ):
        return None
    requested = bool(ASK.search(text))
    follow = requested and FOLLOW.fullmatch(text)
    query = turns[-1]["text"] if follow and turns else text
    scores = []
    for t in topics:
        # Match longest synonyms once. "没有体检报告" must not match a nested "报告".
        pattern = synonyms(tuple(t.terms))
        hits = [
            m
            for m in re.finditer(pattern, query)
            if not re.search(
                r"(?:没有|不想看|不想了解|不需要|不用|否认|无|没|不是|不伴|并非)(?:明显|任何|出现)?$",
                query[: m.start()],
            )
        ]
        if not hits or not active(t):
            continue
        action = any(a in query for a in t.actions)
        score = round(
            0.52 + 0.24 * action + 0.14 * requested + 0.10 * (len({m.group() for m in hits}) > 1), 2
        )
        scores.append((score, t))
    scores.sort(key=lambda pair: pair[0], reverse=True)
    if not scores or scores[0][0] < (policy.requested if requested else policy.minimum):
        return None
    if len(scores) > 1 and scores[0][0] - scores[1][0] < policy.margin:
        from .studio import tiebreak

        pick = tiebreak(scores, query)
        if not pick:
            return None
        return *pick, bool(re.search("视频|演示|动画|短片", text))
    score, t = scores[0]
    video = bool(re.search("视频|演示|动画|短片", text))
    return t, score, video


# External text is never executed, inserted in a prompt or rendered as HTML.
_cache = {}
_recent = deque()
_lock = threading.Lock()


def summary_sentence(item):
    """Only a complete, plain-text introductory sentence. Do not prompt with search results."""
    from . import consult, governance

    raw = item.findtext("./content[@name='FullSummary']", "")
    text = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", raw)).split())
    first = re.match(r"^[A-Z][^.!?<>]{18,260}[.!?](?=\s|$)", text)
    if not first:
        return ""
    sentence = first.group()
    if any(rule.search(sentence) for rule in (consult.UNSAFE, governance.PII, governance.PROMPT)):
        return ""
    return sentence


_pending = {}
_search_slots = threading.BoundedSemaphore(8)


def search(t):
    from . import reliability as rt

    cache_key = (t.query, tuple(t.relevant))
    with _lock:
        cached = _cache.get(cache_key)
        if cached and time.monotonic() < cached[0]:
            rt.count("search_hit")
            return cached[1:]
        waiting = _pending.get(cache_key)
        if not waiting:
            _pending[cache_key] = threading.Event()
    if waiting:
        rt.count("search_shared")
        waiting.wait(2)
        with _lock:
            item = _cache.get(cache_key)
            return item[1:] if item and item[0] > time.monotonic() else ([], "offline")
    try:
        if not _search_slots.acquire(blocking=False):
            return [], "offline"
        try:
            with rt.circuit("search"):
                rows, state = _fetch(t)
        finally:
            _search_slots.release()
        with _lock:
            if len(_cache) >= 2048:
                _cache.pop(next(iter(_cache)))
            _cache[cache_key] = (time.monotonic() + (15 if state == "offline" else 43200), rows, state)
        return rows, state
    except (OSError, ValueError, httpx.HTTPError, ElementTree.ParseError):
        rt.count("search_offline")
        return [], "offline"
    finally:
        with _lock:
            _pending.pop(cache_key).set()


def _fetch(t):
    with _lock:
        now = time.monotonic()
        while _recent and now - _recent[0] >= 60:
            _recent.popleft()
        if len(_recent) >= 60:
            return [], "offline"
        _recent.append(now)
    with httpx.stream(
        "GET",
        "https://wsearch.nlm.nih.gov/ws/query",
        params={"db": "healthTopics", "retmax": 5, "term": t.query},
        timeout=httpx.Timeout(4, connect=2.5),
    ) as r:
        r.raise_for_status()
        raw = bytearray()
        for block in r.iter_bytes():
            raw.extend(block)
            if len(raw) > 600000 or time.monotonic() - now > 5:
                raise ValueError("search limit")
    if b"<!" in raw.upper() or b"\0" in raw:
        raise ValueError("declarations disabled")
    rows = []
    for item in ElementTree.fromstring(raw).findall("./list/document"):
        url = item.get("url", "")
        parts = urlsplit(url)
        title = html.unescape(
            re.sub("<[^>]*>", "", item.findtext("./content[@name='title']", ""))
        ).strip()
        if (
            parts.scheme == "https"
            and parts.netloc == "medlineplus.gov"
            and any(term.lower() == title.lower() for term in t.relevant)
            and len(title) <= 100
            and url not in {s["url"] for s in rows}
        ):
            rows.append({"title": title, "url": url, "excerpt": summary_sentence(item)})
    state = "found" if rows else "empty"
    return rows[:2], state


WEB_TAIL_SECONDS = 0.30
LOCAL_SEARCH_SECONDS = 1.5


def search_budget(provider):
    # Local-only answers typically finish immediately; allow time for an opted-in lookup.
    return WEB_TAIL_SECONDS if provider else LOCAL_SEARCH_SECONDS


def unavailable(selection, reason):
    from . import reliability as rt

    rt.count(reason)
    return {**links(selection, False), "web": "offline"}


def optional_links(selection):
    """Run in the dedicated search pool. Only an approved topic reaches this worker."""
    try:
        return links(selection, True)
    except Exception:  # noqa: BLE001 - optional retrieval cannot discard a checked answer
        return unavailable(selection, "search_error")


def links(selection, web):
    if not selection:
        return None
    t, score, video = selection
    from .governance import policy

    refs, state = search(t) if web and policy()["search"] else ([], "off")
    return {"key": t.base(), "score": score, "video": video, "web": state, "links": refs}


def present(ref):
    if not ref:
        return None
    topic = next((t for t in candidates()[1] if t.base() == ref["key"] and active(t)), None)
    if not topic:
        return None
    return {
        **ref,
        "title": topic.title,
        "has_image": topic.image != "",
        "has_video": topic.video != "",
        "revision": topic.revision,
        "sections": [heading for heading, _ in topic.steps],
        "video": topic.video != "" and (ref["video"] or topic.image == ""),
        "source": topic.source,
        "url": topic.url,
        "steps": [line for _, line in topic.steps],
    }


def guide_info(guide):
    if not guide or guide.get("synced_at") or not guide.get("department"):
        return guide
    # Only confirmed positive signals can attach a current, local educational card.
    signals = set(guide["signals"])
    topic = next((t for t in candidates()[1] if signals.intersection(t.terms) and active(t)), None)
    if not topic:
        return guide
    return {**guide, "learning": present(links((topic, 1.0, False), False))}


def instruction(selection):
    if not selection:
        return ""
    t = selection[0]
    return "\n【本轮本地资料卡 [1]，仅作参考】" + t.title + "。" + "。".join(b for _, b in t.steps)
