"""Suggest a navigation action, never diagnose or initiate data sharing."""

import re

COMMON = r"发烧|发热|低热|高热|咳嗽|干咳|咳痰|流鼻涕|鼻塞|头疼|头痛|头晕|恶心|呕吐|腹泻|腹痛|胃痛|胃疼|嗓子疼|咽痛|失眠|睡不着|心慌|皮疹|瘙痒|乏力|疼痛|腹胀|咽喉痛|胸痛|呼吸困难"

DECLINE = re.compile(
    r"(?:(?<!需)(?<!需要)不需要|(?<!用)不用|(?<!要)不要|(?<!想)不想|无需|不考虑|不打算|不愿|别|暂不|拒绝|取消|先不)"
    r".{0,7}(?:导诊|分诊|就医|挂号|科室|去医院|看医生|就诊|推荐|转诊|看病)"
)
INTENT = re.compile(
    r"(?:挂|去|找|看|约|选|推荐|转|问|就诊)(?:个|到|一下|去|的)?(?:哪一?个?|什么|啥|何|哪个合适的)(?:门诊|医院|科|医生|专家)|"
    r"哪(?:个|一)?科(?:室)?(?:合适|看|挂|就诊|能看)|"
    r"(?:请|帮我|想|要|需要|可以|给我|转|开启|打开|开始|进入|去|如何|怎么).{0,5}(?:挂号|导诊|分诊|找医生|推荐(?:一个|个)?科室|选科室|预约门诊)|"
    r"挂.{0,5}科的?号|^(?:智慧导诊|导诊|分诊|挂号|选科室|推荐科室|挂哪科)[吗呢啊？?。！!]*$"
)
VISIT = re.compile(
    r"(?:需要|要不要|用不用|该不该|是否|想|打算|应该|有必要|什么时候|哪[里儿])"
    r".{0,7}(?:医院|门诊|就医|就诊|看病|复诊|看医生|看大夫)|"
    r"(?:医院|就医|门诊|就诊|看医生|复诊)(?:吗|么|吗[？?])"
)
CHANGE = re.compile(
    r"越来越|加重|更严重|更明显|没(?:有)?好转|不见好|反复|持续不缓解|一直没好|一直不好|还没好|影响(?:工作|睡眠|生活)"
)
INFO = re.compile(
    r"科普|是什么意思|怎么理解|如何理解|只想了解|举个例子|假如|假设|比如|学习|什么是|导诊流程|挂号费"
)
DENY = re.compile(r"(?:没有|否认|无|不再|没|未出现|并非|不伴|不是)(?:明显|任何|出现)?$")
SYMPTOM = re.compile(COMMON + r"|肚子疼|腰疼|膝盖疼|牙疼|耳痛|鼻涕|拉肚子|眼睛疼|背痛|肩颈痛")


def has_symptom(text: str) -> bool:
    return any(not DENY.search(text[: m.start()]) for m in SYMPTOM.finditer(text))


def intent(text: str) -> str | None:
    current = re.sub(r"\s+", "", text)
    if DECLINE.search(current) or re.search(r"科普|假如|假设|比如|举个例子|挂号费|导诊流程", current):
        return None
    if INTENT.search(current):
        return "department"
    if VISIT.search(current):
        return "visit"
    return None


def only_navigation(text: str) -> bool:
    """混合咨询、报告和长主诉仍走问诊流程。"""
    return bool(
        len(text) <= 64
        and intent(text) == "department"
        and re.search(
            r"(?:挂|看|去|选)(?:哪一?个?|什么|啥)科(?:室)?(?:合适|好|的号)?[呀呢啊吗？?。!！ ]*$|^(?:智慧导诊|导诊|分诊|挂号|选科室|推荐科室)$",
            text,
        )
        and not re.search(
            r"怎么|为什么|严重|治疗|药|报告|检查|危险|原因|图片|视频|急诊|怎么办|能否|如何|正常", text
        )
    )


def suggest(turns: list[dict]) -> str | None:
    """Return one explainable reason for the last user turn, independently of model output."""
    if not turns or turns[-1]["urgent"]:
        return None
    current = re.sub(r"\s+", "", turns[-1]["text"])
    if explicit := intent(current):
        return explicit
    if DECLINE.search(current) or INFO.search(current):
        return None
    # A prior opt-out suppresses implicit nudges until an explicit request.
    if any(DECLINE.search(t["text"]) for t in turns[:-1]):
        return None
    if "report" in turns[-1]["sources"] or re.search(r"报告|参考区间|体检单|指标|化验单", current):
        return None
    if CHANGE.search(current) and not re.search(
        r"(?:没(?:有)?|未|并未|无)(?:明显|出现|再)?(?:加重|更|反复)|好转了|已经好了", current
    ):
        recent = [t for t in turns[-3:] if "report" not in t["sources"]]
        if any(has_symptom(t["text"]) and not INFO.search(t["text"]) for t in recent):
            return "progression"
    return None
