"""Anonymous browser isolation in the paired, single-host deployment."""

import hashlib
import os
import re
import secrets

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import get_db
from .models import VisitorGrant

COOKIE = "zhiwen_device"


def scoped_db(request: Request, response: Response, db: Session = Depends(get_db)):
    if not os.getenv("MAAS_HOME"):
        return db
    response.headers["Cache-Control"] = "no-store"
    if request.headers.get("sec-fetch-site") == "cross-site":
        raise HTTPException(403, "请从导诊页面操作")
    is_bridge = request.url.path.startswith("/api/triage/handoffs")
    if is_bridge:
        # Same-host server handoff sends a digest, not the raw browser secret.
        owner = request.headers.get("x-guide-owner", "")
        if not re.fullmatch("[a-f0-9]{64}", owner):
            raise HTTPException(401, "请从问诊页重新发起")
    else:
        value = request.cookies.get(COOKIE, "")
        valid = bool(re.fullmatch("[a-zA-Z0-9_-]{43}", value))
        if not valid:
            value = secrets.token_urlsafe(32)
        if request.method == "POST" and not valid:
            response.set_cookie(
                COOKIE,
                value,
                path="/api",
                max_age=604800,
                httponly=True,
                samesite="strict",
                secure=request.url.scheme == "https",
            )
        owner = hashlib.sha256(value.encode()).hexdigest()
    db.info["visitor"] = owner
    check(db, "session", request.path_params.get("sid"))
    check(db, "appointment", request.path_params.get("apt_id"))
    return db


def bind(db, kind, key):
    if owner := db.info.get("visitor"):
        db.add(VisitorGrant(kind=kind, key=key, owner=owner))


def check(db, kind, key):
    if key and (owner := db.info.get("visitor")):
        item = db.get(VisitorGrant, (kind, key))
        if not item or item.owner != owner:
            raise HTTPException(404, "记录不存在或当前浏览器无权访问")


def restrict(db, query, kind, column):
    if owner := db.info.get("visitor"):
        ids = select(VisitorGrant.key).where(VisitorGrant.kind == kind, VisitorGrant.owner == owner)
        return query.where(column.in_(ids))
    return query
