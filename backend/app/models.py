"""Pydantic request/response models for PhantomAI API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ActivityInput(BaseModel):
    logins: int = Field(..., ge=0, le=1000)
    after_hours_logins: int = Field(..., ge=0, le=1000)
    usb_connects: int = Field(..., ge=0, le=1000)
    files_copied: int = Field(..., ge=0, le=100000)
    external_emails: int = Field(..., ge=0, le=10000)
    uploads: int = Field(..., ge=0, le=10000)


class AnalyzeRequest(BaseModel):
    user_id: str = Field(..., min_length=1)
    activity: ActivityInput
    sensitivity: Literal["Public", "Internal", "Confidential", "Highly Confidential"]
    destination: Literal["Approved storage", "Unknown", "Personal upload"]


class FeedEventRequest(BaseModel):
    user_id: str = Field(..., min_length=1)
    activity: ActivityInput
    sensitivity: Literal["Public", "Internal", "Confidential", "Highly Confidential"]
    destination: Literal["Approved storage", "Unknown", "Personal upload"]
    source_tag: str = Field(default="external_api", min_length=1, max_length=40)


class AutoFeedRequest(BaseModel):
    count: int = Field(default=10, ge=1, le=100)
    interval_seconds: int = Field(default=2, ge=1, le=60)


class MonitorStartRequest(BaseModel):
    interval_seconds: float = Field(default=1.0, ge=0.5, le=60.0)


class IncidentResponse(BaseModel):
    id: str
    timestamp: str
    user_id: str
    user_name: str
    department: str
    activity: ActivityInput
    sensitivity: str
    sensitivity_value: float
    destination: str
    trust_value: float
    anomaly: float
    reasons: list[str]
    source: str
    risk: float
    action: Literal["Allow", "Warn", "Hold", "Block"]
    review_status: str
    reviewed_at: str | None = None
    origin: str = "manual"
    scenario: str | None = None
