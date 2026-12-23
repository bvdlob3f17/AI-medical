"""Consultation policies. Every structured fact points at a user turn."""

import logging
import re

from . import cloud, routing

logger = logging.getLogger(__name__)
ALARM = re.compile(
    r"胸(?:口|部)?(?:剧烈|突然|很|好|有点|持续|闷)?(?:疼|痛)|呼吸困难|喘不(?:过|上)(?:来)?气|不能呼吸|无法呼吸|呼吸停止|突然胸闷|"
    r"严重气促|大出血|昏迷|失去意识|(?:没了?|没有|失去)(?:呼吸(?!困难|不畅|急促)|意识(?!模糊|障碍)|心跳(?!加快))|意识(?:丧失|模糊|不清)|不省人事|叫不醒|突然(?:偏瘫|说不出话|一侧(?:肢体|手脚)无力)|"
    r"口角歪斜|半身不遂|抽搐|咯血|咳血|呕血|自杀|想死|不想活|服药过量|吃了整瓶"
)
NEGATED = re.compile(r"(?:没有|无|否认|未出现|不存在|不伴|没有出现|并无|没)(?:明显|任何)?$")
UNSAFE = re.compile(
    r"\d+\s*(?:毫克|[mμ]g|片|粒|胶囊|滴|毫升|ml|单元)|(?:一|两|三|半)片|"
    r"确诊为|你(?:就是|患有|得了|肯定是)|可以排除|不必就医|不用去医院|无需就医|"
    r"(?:建议|可以|请|应当|需要|立即)(?:你|您|自行)?(?:服用|口服|注射|停药|加量|减量|换药)|https?://",
    re.IGNORECASE,
)
DURATION = r"(?:[近最过去已有这大约了个半\d一二三四五六七八九十两几]+(?:小时|分钟|星期|天|周|年|月)|今天|昨[天晚]|前天|今早|刚才)"
FIELDS = {
    "不适表现": routing.COMMON,
    "时间线索": DURATION,
    "测量记录": r"(?:体温|血压|心率|血糖|血氧)?\s*\d+(?:\.\d+)?\s*(?:℃|度|°C|mmol/L|g/L|mmHg|次/分|%)",
}
URGENT_TEXT = "描述中可能有急危信号。若症状正在发生，请立即拨打 120（中国大陆）或请身边的人协助呼救，不要等待在线回复。请让现场医护人员判断。"


def emergency(text: str) -> bool:
    compact = re.sub(r"\s+", "", text)
    for m in ALARM.finditer(compact):
        before = compact[: m.start()]
        # Only skip direct negations. Uncertain or changing descriptions are handled conservatively.
        if not NEGATED.search(before) or before.endswith(("突然没有", "突然失去", "现在没有了")):
            return True
    return False


def summarize(turns: list[dict]) -> list[dict]:
    facts = []
    seen = set()
    for i, turn in enumerate(turns, 1):
        text = turn["text"]
        if i == 1:
            facts.append({"label": "最初咨询", "value": text, "turn": i})
        for label, expr in FIELDS.items():
            for m in re.finditer(expr, text, re.IGNORECASE):
                value = m.group().strip()
                if label == "不适表现":
                    # Keep the source clause intact to preserve negation, hypotheses and family history.
                    left = re.split(r"[，,。！？；;\n]", text[: m.start()])[-1]
                    right = re.split(r"[，,。！？；;\n]", text[m.end() :])[0]
                    value = (left + m.group() + right).strip()
                if (label, value) not in seen:
                    facts.append({"label": label, "value": value, "turn": i})
                    seen.add((label, value))
        if "report" in turn["sources"]:
            facts.append({"label": "报告文字", "value": text, "turn": i})
        if re.search("过敏|服用|吃了|用药|病史|慢性病", text):
            facts.append({"label": "病史与用药线索", "value": text, "turn": i})
    return facts


def urgent():
    return {"answer": URGENT_TEXT, "question": "", "choices": [], "urgent": True, "engine": "safety"}


def local(turns: list[dict], text: str, sources: list[str], degraded: bool) -> dict:
    prior = [t["question"] for t in turns]
    all_text = " ".join([t["text"] for t in turns] + [text])
    topics = [
        (
            "report" in sources or re.search("报告|参考值|指标|血常规", text),
            "单个数值需要结合本次报告的单位、参考区间和症状理解。请核对原件，识别文字可能有误，异常标记本身不能确定疾病。",
            "你希望了解哪个项目？请一起提供数值、单位和参考区间。",
            [],
        ),
        (
            re.search("药|剂量|漏服|处方", text),
            "用药需要结合药名、规格、其他用药和过敏史。请勿自行调整剂量或疗程，具体方案请向开药医生或药师确认。",
            "你想了解哪种药、遇到了什么问题？",
            ["漏服了药", "担心重复用药", "出现不适"],
        ),
        (
            re.search("睡眠|睡不着|失眠", all_text),
            "可以记录入睡、夜醒、起床时间和白天精神状态，以便向医生说明睡眠变化。",
            "主要是入睡困难、容易醒，还是早醒？",
            ["入睡困难", "容易醒", "早醒"],
        ),
        (
            re.search("咳|发热|发烧|嗓子|鼻塞", all_text),
            "可以记录体温变化、咳嗽时段和有无痰，方便医生了解病程。如出现呼吸困难等急症，请立即呼救。",
            "有测过体温吗？最高多少度？",
            ["还没测量", "体温正常", "有发热"],
        ),
        (
            re.search("胃|腹|肚子", all_text),
            "就诊时可以说明不适的具体位置、与进食的关系及排便变化。",
            "不舒服的部位在哪里？",
            ["上腹部", "下腹部", "肚脐周围", "说不清"],
        ),
    ]
    answer = "可以先描述最困扰你的不适，包括位置、出现时间和变化。我会帮你梳理就医时需要说明的信息。"
    questions = []
    for matched, advice, q, opts in topics:
        if matched:
            answer = advice
            questions.append((q, opts))
            break
    if not re.search(DURATION, all_text):
        questions.append(("这种情况大概持续多久了？", ["今天刚出现", "两三天", "一周以上", "不确定"]))
    questions.extend(
        [
            ("和刚开始相比，现在有什么变化？", ["有所减轻", "差不多", "更明显了"]),
            ("还有其他不舒服的地方吗？", ["没有其他不适", "不太确定"]),
            ("有什么需要补充的病史、用药或过敏情况吗？", ["没有", "不清楚"]),
        ]
    )
    question, choices = next(((q, c) for q, c in questions if q not in prior), ("", []))
    if len(turns) >= 4 or "小结" in text:
        question, choices = "", []
        answer = "已把你的描述归入问诊小结。请核对时间、症状和用药信息。如仍有不适或症状加重，请及时线下就诊。"
    if routing.intent(text) == "department":
        answer = "我可以帮你初步选科。请核对下面的描述，确认后就能在这里查看建议。"
        question, choices = "", []
        if not routing.has_symptom(all_text):
            question = "如果还没说明具体情况，可以先补充主要不适或想咨询的检查项目。"
    elif re.fullmatch(r"(?:hello|hi|你好|您好|在吗|嗨)[！!，。？? ]*", text, re.IGNORECASE):
        answer, question, choices = (
            "你好，我是小知。可以帮你理解报告、梳理不适和准备就医。",
            "你想了解什么健康问题？",
            [],
        )
    return {
        "answer": answer,
        "question": question,
        "choices": choices,
        "urgent": False,
        "engine": "fallback" if degraded else "local",
    }


def checked(output: cloud.Reply) -> dict | None:
    if output.urgent:
        return urgent()
    from .reliability import PII

    if any(r.search(" ".join([output.answer, output.question, *output.choices])) for r in (PII, UNSAFE)):
        return None
    return {**output.model_dump(), "engine": "glm"}


def fallback(turns, body, call):
    answer = local(turns, body.text, body.sources, bool(call.provider))
    if call.frames:
        answer.update(
            answer="本次未能完成画面分析。请用文字补充关键细节，或选择其他视觉模型重试。",
            question="",
            choices=[],
        )
    elif call.selection and not routing.intent(body.text):
        topic = call.selection[0]
        answer.update(answer="。".join(step[1] for step in topic.steps) + "。", question="", choices=[])
    return answer


def respond(turns: list[dict], body, call: cloud.Call) -> dict:
    text = body.text
    if call.urgent or emergency(text):
        return urgent()
    if call.provider:
        try:
            result = checked(cloud.ask(turns, call))
            if result:
                return result
            from .governance import incident

            incident("output")
            logger.warning("consult.fallback policy")
        except cloud.httpx.HTTPError as exc:
            logger.warning("consult.fallback transport=%s", type(exc).__name__)
        except (ValueError, TypeError, AttributeError, KeyError, IndexError):
            logger.warning("consult.fallback schema")
    return fallback(turns, body, call)
