"""Validated requests and responses for the local dashboard API."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from edge.bin_layout import WasteCategory
from .config import validate_camera_url


class SortingStatus(str, Enum):
    SUCCESS = "success"
    NEEDS_REVIEW = "needs_review"
    FAILED = "failed"


class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CameraUrlRequest(StrictRequest):
    url: str = Field(min_length=1, max_length=2048)

    @field_validator("url")
    @classmethod
    def valid_url(cls, value: str) -> str:
        return validate_camera_url(value)


class CameraTestRequest(CameraUrlRequest):
    timeout_seconds: float = Field(default=8.0, ge=1.0, le=30.0)


class CameraTestResponse(BaseModel):
    connected: bool
    message: str
    width: int | None = None
    height: int | None = None


class ControllerConnectRequest(StrictRequest):
    mode: Literal["simulation", "hardware"]
    port: str | None = Field(default=None, min_length=1, max_length=200)

    @field_validator("port")
    @classmethod
    def strip_port(cls, value: str | None) -> str | None:
        return value.strip() if value else None


class SortingRecordRequest(StrictRequest):
    category: WasteCategory
    sorting_status: SortingStatus = SortingStatus.NEEDS_REVIEW
    manual_reviewed: bool = False
    sorting_completed: bool = False


class SortRequest(StrictRequest):
    category: WasteCategory
    manual_reviewed: bool = False


class HomeRequest(StrictRequest):
    direction: Literal[-1, 1]
    max_steps: int = Field(ge=1, le=100000)


class CalibrationRequest(StrictRequest):
    action: Literal["begin", "capture", "save", "cancel", "jog", "select"]
    bin: int | None = Field(default=None, ge=0, le=5)
    steps: int | None = Field(default=None, ge=-100000, le=100000)


class AgentStatus(BaseModel):
    machine: dict
    camera: dict
    ai: dict
    esp32: dict
    backend: dict
