from enum import Enum
from typing import Dict, Any, Optional, List
from datetime import datetime, timezone
from pydantic import BaseModel, Field


class UserRole(str, Enum):
    ADMIN = "ADMIN"
    OPERATOR = "OPERATOR"
    AUDITOR = "AUDITOR"
    VIEWER = "VIEWER"


class RunStatus(str, Enum):
    SUBMITTED = "SUBMITTED"
    ANALYZING = "ANALYZING"
    NEEDS_APPROVAL = "NEEDS_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXECUTING = "EXECUTING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class StepType(str, Enum):
    AI_REASONING = "AI_REASONING"
    API_CALL = "API_CALL"
    DATABASE_MUTATION = "DATABASE_MUTATION"
    USER_PROMPT = "USER_PROMPT"
    SECURITY_GUARDRAIL = "SECURITY_GUARDRAIL"


class TenantCreate(BaseModel):
    slug: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-z0-9-]+$")
    name: str = Field(..., min_length=2, max_length=150)
    plan: str = Field(default="enterprise")
    max_auto_approve_amount: float = Field(default=10000.0, ge=0.0)


class TenantDetail(BaseModel):
    id: str
    slug: str
    name: str
    plan: str
    max_auto_approve_amount: float
    created_at: datetime


class WorkflowCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=255)
    description: str = Field(default="")
    category: str = Field(..., min_length=2, max_length=100)
    requires_approval: bool = True
    risk_threshold: float = Field(default=0.50, ge=0.0, le=1.0)
    config: Dict[str, Any] = Field(default_factory=dict)


class WorkflowDetail(BaseModel):
    id: str
    tenant_id: str
    title: str
    description: str
    category: str
    requires_approval: bool
    risk_threshold: float
    is_active: bool = True
    config: Dict[str, Any] = Field(default_factory=dict)
    created_by: str = "SYSTEM"
    created_at: datetime


class WorkflowRunRequest(BaseModel):
    workflow_id: str
    input_payload: Dict[str, Any]
    user_id: str = "operator-1"


class ApprovalDecisionRequest(BaseModel):
    reviewer_id: str
    decision: str  # "APPROVED" or "REJECTED"
    reason: Optional[str] = None


class StepExecutionRecord(BaseModel):
    step_number: int
    step_name: str
    step_type: StepType
    status: str
    latency_ms: int = 0
    token_usage_in: int = 0
    token_usage_out: int = 0
    result: Optional[Dict[str, Any]] = None


class WorkflowRunDetail(BaseModel):
    id: str
    tenant_id: str = "default"
    workflow_id: str
    triggered_by: str
    status: RunStatus
    risk_score: float
    risk_factors: List[str] = Field(default_factory=list)
    ai_provider: str = "deterministic-policy-engine"
    input_payload: Dict[str, Any]
    output_result: Optional[Dict[str, Any]] = None
    steps: List[StepExecutionRecord] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None


class WebhookCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    url: str = Field(..., min_length=8, max_length=500)
    events: List[str] = Field(
        default_factory=lambda: [
            "run.triggered",
            "run.needs_approval",
            "run.approved",
            "run.rejected",
            "run.completed",
            "security.alert",
        ]
    )
    secret: Optional[str] = None


class WebhookDetail(BaseModel):
    id: str
    tenant_id: str
    name: str
    url: str
    events: List[str]
    is_active: bool
    last_status_code: Optional[int] = None
    last_delivered_at: Optional[datetime] = None
    created_at: datetime


class AuditLogEntry(BaseModel):
    id: str
    tenant_id: str
    seq: int
    entity_type: str
    entity_id: str
    action: str
    actor_id: str
    prev_state: Optional[Dict[str, Any]] = None
    new_state: Optional[Dict[str, Any]] = None
    prev_checksum: str
    checksum: str
    timestamp: str


class AuditVerificationResult(BaseModel):
    tenant_id: str
    valid: bool
    checked_entries: int
    head_checksum: Optional[str] = None
    broken_at_seq: Optional[int] = None
    detail: str
