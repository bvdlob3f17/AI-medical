"""Trusted model catalog. Browser input is an opaque selection, never a URL or credential."""

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException

from . import settings

log = logging.getLogger(__name__)
NAME = re.compile(r"[\w./:-]{1,96}")
OLLAMA = "http://127.0.0.1:11434"
_discovered = {}


@dataclass(frozen=True)
class Provider:
    name: str
    endpoint: str
    key: str = field(repr=False)
    vision: bool = False
    structured: bool = True

    @property
    def id(self):
        return hashlib.sha256((self.endpoint + "\n" + self.name).encode()).hexdigest()[:24]

    @property
    def local(self):
        return urlsplit(self.endpoint).hostname in {"localhost", "127.0.0.1", "::1"}

    def public(self):
        return {
            "id": self.id,
            "name": self.name,
            "vision": self.vision,
            "host": urlsplit(self.endpoint).netloc,
            "local": self.local,
        }

    def headers(self):
        return {"Authorization": "Bearer " + self.key} if self.key else {}


def read_config(path):
    result = []
    for item in json.loads(path.read_text(encoding="utf-8-sig")):
        name = item["name"]
        url = item["endpoint"]
        key_name = item.get("key_env", "")
        if (
            not NAME.fullmatch(name)
            or not isinstance(item.get("vision", False), bool)
            or not isinstance(item.get("structured", True), bool)
        ):
            raise ValueError("invalid model")
        if key_name and not re.fullmatch(r"MODEL_[A-Z0-9_]+_KEY", key_name):
            raise ValueError("invalid key reference")
        key = settings.setting(key_name) if key_name else ""
        model = Provider(name, url, key, item.get("vision", False), item.get("structured", True))
        parts = urlsplit(url)
        if (
            not parts.hostname
            or parts.username
            or parts.password
            or parts.query
            or parts.fragment
            or not parts.path.endswith("/chat/completions")
            or (parts.scheme != "https" and not (parts.scheme == "http" and model.local))
        ):
            raise ValueError("invalid endpoint")
        if (key_name or not model.local) and not key:
            continue
        result.append(model)
    return result


@dataclass(frozen=True)
class Routed(Provider):
    identity: str = ""
    origin: str = ""
    on_device: bool = False

    @property
    def id(self):
        return self.identity

    @property
    def local(self):
        return self.on_device

    def public(self):
        return {**super().public(), "host": self.origin}


def catalog():
    from .governance import policy

    p = policy()
    from . import gateway as gw

    items = {} if settings.setting("PILOT_REQUIRE_GATEWAY") == "1" else inventory()
    if gw.INTERNAL:
        from sqlalchemy.orm import Session

        from . import governance as g
        from . import store

        if g._state and g._state[0] is store.engine:
            with Session(store.engine) as db:
                for r in g.rows(db, "route"):
                    mid = r.body["model"]
                    if "consult" not in r.body["targets"]:
                        items.pop(mid, None)
                        continue
                    m = db.get(g.Record, mid)
                    if not m or (m.kind == "provider" and not m.body["enabled"]):
                        continue
                    d = m.body
                    items[mid] = Routed(
                        d["name"],
                        "http://127.0.0.1:"
                        + settings.setting("MAAS_PORT", "8017")
                        + "/v1/chat/completions",
                        gw.INTERNAL + ":consult",
                        d.get("vision", False),
                        True,
                        mid,
                        d.get("host", "本地训练"),
                        d.get("local", True),
                    )
    return {k: v for k, v in items.items() if k not in p["disabled"] and (v.local or p["cloud"])}


def inventory():
    items = []
    if settings.CLOUD:
        items.append(
            Provider(
                settings.MODEL,
                settings.ENDPOINT,
                settings.KEY,
                settings.MODEL.lower().startswith(("glm-5.3-flash", "glm-4.6v", "glm-4.5v")),
            )
        )
        items.append(Provider("glm-4.6v-flash", settings.ENDPOINT, settings.KEY, True, False))
    path = settings.ROOT / "providers.json"
    if path.is_file():
        try:
            items.extend(read_config(path))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            log.warning("invalid providers.json; extensions disabled")
    items.extend(_discovered.values())
    return {item.id: item for item in items}


def discover():
    global _discovered
    items = {}
    try:
        with httpx.Client(base_url=OLLAMA, trust_env=False, timeout=1.5) as client:
            names = client.get("/api/tags").raise_for_status().json()["models"]
            for item in names[:12]:
                name = item["name"]
                if not NAME.fullmatch(name) or "cloud" in name.lower() or item.get("remote_host"):
                    continue
                meta = client.post("/api/show", json={"model": name}).raise_for_status().json()
                caps = meta.get("capabilities", [])
                if meta.get("remote_host") or meta.get("remote_model") or "completion" not in caps:
                    continue
                model = Provider(name, OLLAMA + "/v1/chat/completions", "", "vision" in caps)
                items[model.id] = model
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        pass
    _discovered = items
    return len(items)


def choose(body):
    if not body.cloud:
        if body.model_id or body.frames:
            raise HTTPException(422, "请确认所选模型和图像授权。")
        return None
    models = catalog()
    if body.model_id:
        if body.model_id not in models:
            raise HTTPException(409, "模型已变更，请刷新模型列表后重新选择。")
        return models[body.model_id]
    if body.frames:
        raise HTTPException(422, "请选择支持图像的模型。")
    if settings.CLOUD:
        provider = next(
            (m for m in models.values() if m.name == settings.MODEL and m.endpoint == settings.ENDPOINT),
            None,
        )
        if not provider:
            raise HTTPException(409, "默认模型已暂停，请重新选择")
        return provider
    return None
