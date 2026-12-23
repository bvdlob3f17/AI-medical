from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class CreateSession(BaseModel):
    age: int | None = Field(default=None, ge=0, le=120)
    gender: Literal["male", "female"] | None = None
    hospital_type: str = "general"
    text: str | None = Field(default=None, max_length=1000)
    symptoms: list[str] = Field(default_factory=list)
    city: str | None = None
    lat: float | None = None
    lon: float | None = None


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    city: str | None = None
    lat: float | None = None
    lon: float | None = None


class AnswerIn(BaseModel):
    symptom_id: str
    answer: Literal["yes", "no", "unknown"]


class AppointmentIn(BaseModel):
    session_id: str | None = None
    doctor_id: str
    patient_name: str = Field(min_length=1, max_length=32)
    phone: str
    slot: str
    hospital_name: str | None = None
    dept_name: str | None = None
    doctor_name: str | None = None
    fee: int | None = None
    channel: Literal["in_app", "miniprogram"] = "in_app"

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        if not re.fullmatch(r"1\d{10}", v):
            raise ValueError("请输入 11 位手机号")
        return v


class MiniProgramHandoffIn(BaseModel):
    session_id: str | None = None
    hospital_id: str = Field(min_length=1, max_length=64)
    hospital_name: str = Field(min_length=1, max_length=128)
    dept_name: str = Field(min_length=1, max_length=64)
    doctor_id: str = ""
    doctor_name: str = ""
    slot: str = ""
    fee: int = 30


class MiniProgramCallbackIn(BaseModel):
    ticket: str = Field(min_length=6, max_length=32)
    patient_name: str = Field(min_length=1, max_length=32)
    phone: str
    slot: str | None = None

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        if not re.fullmatch(r"1\d{10}", v):
            raise ValueError("请输入 11 位手机号")
        return v


class LLMSettingIn(BaseModel):
    api_base: str = ""
    api_key: str = ""
    model: str = ""
