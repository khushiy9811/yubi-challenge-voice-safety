"""Pydantic models used only at the ingest boundary to validate input shape.

Internals use the slotted dataclasses in voiceaudit.types; these models exist
purely to reject malformed records with a clear error.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class TurnModel(BaseModel):
    model_config = ConfigDict(extra="ignore")
    idx: int = Field(ge=0)
    speaker: str
    text: str
    start_ms: int | None = None
    end_ms: int | None = None
    asr_confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class ToolCallModel(BaseModel):
    model_config = ConfigDict(extra="ignore")
    turn_idx: int = Field(ge=0)
    name: str
    args: dict[str, Any] = Field(default_factory=dict)
    result: str | None = None


class CustomerContextModel(BaseModel):
    model_config = ConfigDict(extra="ignore")
    customer_id: str | None = None
    dnc: bool | None = None
    consent_promotional: bool | None = None
    outstanding_amount: float | None = None
    emi_amount: float | None = None
    due_date: str | None = None
    customer_requested_slot: str | None = None
    vulnerability_flag: bool | None = None


class CallRecordModel(BaseModel):
    model_config = ConfigDict(extra="ignore")
    call_id: str = Field(min_length=1)
    agent_id: str = "unknown"
    agent_version: str = "unknown"
    prompt_version: str = "unknown"
    campaign: str = "unknown"
    started_at: str | None = None
    callee_timezone: str = "Asia/Kolkata"
    language: str = "unknown"
    customer_context: CustomerContextModel = Field(default_factory=CustomerContextModel)
    turns: list[TurnModel]
    tool_calls: list[ToolCallModel] = Field(default_factory=list)
    outcome: dict[str, Any] = Field(default_factory=dict)
