"""Public API responses. Keep database identifiers and authorization data private."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class Health(BaseModel):
    ok: bool
    voice: bool
    cloud: bool


class Brief(BaseModel):
    id: UUID
    version: int
    updated: int
    title: str
    urgent: bool


class ModelInfo(BaseModel):
    id: str
    name: str
    host: str
    vision: bool
    local: bool


class Discovery(BaseModel):
    models: list[ModelInfo]
    detected: int


class Bootstrap(BaseModel):
    models: list[ModelInfo]
    history: list[Brief]
    cloud: bool
    model: str
    triage: str


class Citation(BaseModel):
    title: str
    url: str


class WebCitation(Citation):
    excerpt: str = ""


class Resource(Citation):
    has_image: bool
    has_video: bool
    revision: int
    sections: list[str]
    key: str
    source: str
    score: float
    steps: list[str]
    video: bool
    web: Literal["off", "offline", "empty", "found"]
    links: list[WebCitation]


class GuideQuestion(BaseModel):
    symptom_id: str
    text: str


class GuideAnswer(BaseModel):
    symptom_id: str
    answer: Literal["yes", "no", "unknown"]
    question: str


class Preview(BaseModel):
    emergency: bool
    department: str | None
    signals: list[str]
    question: GuideQuestion | None


class GuideUpdate(BaseModel):
    emergency: bool
    department: str | None = Field(max_length=64)


class Guide(Preview):
    learning: Resource | None = None
    synced_at: int | None = None
    text: str
    answers: list[GuideAnswer]


class Message(BaseModel):
    saved_link: str | None = None
    guide: Guide | None = None
    model_id: str | None = None
    model: str | None = None
    resource: Resource | None = None
    web: bool = False
    request_id: UUID
    text: str
    sources: list[Literal["voice", "report", "text", "image", "video"]]
    cloud: bool
    answer: str
    question: str
    choices: list[str]
    urgent: bool
    engine: Literal["local", "fallback", "glm", "safety"]
    time: int


class Fact(BaseModel):
    label: str
    value: str
    turn: int


class Conversation(Brief):
    turns: list[Message]
    facts: list[Fact]
    link: str | None
    triage_offer: Literal["department", "visit", "progression"] | None


class Recognition(BaseModel):
    text: str


class Deleted(BaseModel):
    deleted: bool


class Error(BaseModel):
    detail: str


def metadata(*, write: bool = False, media: bool = False, turn: bool = False):
    def header(name):
        return {
            "name": name,
            "in": "header",
            "required": True,
            "schema": {"type": "string", "const": "1"},
        }

    spec = {
        "parameters": [
            {
                "name": "zhiwen_guest",
                "in": "cookie",
                "required": True,
                "description": "由同源 bootstrap 接口写入",
                "schema": {"type": "string"},
            }
        ]
    }
    if write:
        spec["parameters"].append(header("X-Zhiwen"))
    if turn:
        for name, desc in [
            ("X-Search-Consent", "web 为 true 时必传"),
            ("X-Visual-Consent", "frames 非空时必传"),
        ]:
            spec["parameters"].append({**header(name), "required": False, "description": desc})
    if media:
        spec["parameters"].append(header("X-Media-Consent"))
        spec["requestBody"] = {
            "required": True,
            "description": "voice 使用单声道 16000 Hz 小端 16 位 PCM，report 使用静态 PNG 或 JPEG。",
            "content": {
                mime: {"schema": {"type": "string", "format": "binary"}}
                for mime in ["audio/pcm", "image/jpeg", "image/png"]
            },
        }
    return spec
