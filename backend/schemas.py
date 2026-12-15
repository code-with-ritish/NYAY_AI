"""Pydantic v2 request and response schemas for NyayAI."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150)
    email: str = Field(..., min_length=5, max_length=200)
    mobile: str = Field(..., min_length=8, max_length=20)
    password: str = Field(..., min_length=8, max_length=128)
    workspace_name: str = Field(..., min_length=2, max_length=200)
    workspace_type: str = Field(default="individual")  # individual | law_firm
    role: str = Field(default="advocate")  # advocate | associate | clerk | admin
    bar_enrolment_no: str | None = None
    firm_reg_number: str | None = None
    specialization: str | None = None
    courts_practiced: str | None = None
    preferred_language: str = Field(default="en")
    dpdp_consent: bool = True


class LoginRequest(BaseModel):
    email: str
    password: str


class ForgotPasswordRequest(BaseModel):
    email: str


class ResetPasswordRequest(BaseModel):
    email: str
    otp_code: str
    new_password: str = Field(..., min_length=8, max_length=128)


class VerifyOTPRequest(BaseModel):
    purpose: str  # email_verify | mobile_verify
    otp_code: str


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = None
    mobile: str | None = None
    bar_enrolment_no: str | None = None
    specialization: str | None = None
    courts_practiced: str | None = None
    preferred_language: str | None = None
    workspace_name: str | None = None
    workspace_type: str | None = None
    firm_reg_number: str | None = None
    primary_court: str | None = None
    address: str | None = None
    ai_training_opt_in: bool | None = None


class TeamMemberCreateRequest(BaseModel):
    full_name: str
    email: str
    mobile: str
    password: str = Field(..., min_length=8)
    role: str = Field(default="associate")
    bar_enrolment_no: str | None = None


class CaseCreateUpdate(BaseModel):
    client_id: str | None = None
    case_title: str = Field(..., min_length=2, max_length=300)
    case_number: str = Field(..., min_length=1, max_length=100)
    cnr_number: str | None = None
    case_type: str = Field(..., min_length=1, max_length=100)
    court_name: str = Field(..., min_length=2, max_length=250)
    court_location: str | None = None
    judge_name: str | None = None
    petitioner_name: str = Field(..., min_length=1, max_length=250)
    respondent_name: str = Field(..., min_length=1, max_length=250)
    client_name: str = Field(..., min_length=1, max_length=200)
    opposite_party_name: str | None = None
    advocate_name: str = Field(..., min_length=1, max_length=200)
    filing_date: date | None = None
    next_hearing_date: date | None = None
    previous_hearing_date: date | None = None
    case_status: str = Field(default="Pending")
    case_category: str = Field(default="Civil")
    relevant_sections: str | None = None
    case_description: str | None = None
    important_notes: str | None = None


class CaseRetrievalRequest(BaseModel):
    cnr_number: str | None = None
    case_number: str | None = None
    court_name: str | None = None
    court_level: str = Field(default="district")  # district | high_court | supreme_court | ecourts | india_kanoon
    year: int | None = None
    case_id: str | None = None


class ClientCreateUpdate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=200)
    mobile: str = Field(..., min_length=8, max_length=25)
    email: str | None = None
    address: str | None = None
    id_type: str | None = None
    id_number: str | None = None
    notes: str | None = None
    total_fee_agreed: float = 0.0
    fee_paid: float = 0.0
    payment_notes: str | None = None
    dpdp_consent_obtained: bool = True


class ClientMeetingCreate(BaseModel):
    meeting_date: str
    summary: str
    action_items: str | None = None


class HearingCreate(BaseModel):
    case_id: str | None = None
    event_type: str = Field(default="court_hearing")
    title: str
    hearing_date: date
    hearing_time: str | None = None
    court_room: str | None = None
    purpose: str | None = None
    outcome_notes: str | None = None


class TaskCreateUpdate(BaseModel):
    case_id: str | None = None
    title: str
    description: str | None = None
    due_date: date
    priority: str = Field(default="Medium")
    status: str = Field(default="Pending")


class AIQueryRequest(BaseModel):
    case_id: str | None = None
    question: str = Field(..., min_length=2)
    language: str | None = None


class DraftGenerateRequest(BaseModel):
    case_id: str | None = None
    template_type: str
    title: str | None = None
    custom_instructions: str | None = None
    language: str | None = None


class DraftUpdateRequest(BaseModel):
    title: str | None = None
    content_markdown: str | None = None
    approve: bool | None = None


class DocumentNoteUpdate(BaseModel):
    category: str | None = None
    notes: str | None = None
