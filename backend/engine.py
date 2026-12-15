import hashlib
import json
import secrets
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import func
from .ai_analyzer import AIRiskAnalyzer
from .config import config
from .database import (
    ApprovalRequestRow,
    AuditLogRow,
    DatabaseManager,
    StepExecutionRow,
    TenantRow,
    UserRow,
    WebhookRow,
    WorkflowRow,
    WorkflowRunRow,
)
from .models import (
    AuditLogEntry,
    AuditVerificationResult,
    RunStatus,
    StepExecutionRecord,
    StepType,
    TenantDetail,
    WebhookDetail,
    WorkflowDetail,
    WorkflowRunDetail,
)
from .webhooks import WebhookDispatcher, validate_webhook_url

DEFAULT_TENANT_ID = "default"
GENESIS_CHECKSUM = "GENESIS"


class WorkflowEngine:
    """
    Multi-tenant, persistent Human-in-the-Loop AI Workflow Engine met:
    - SQLAlchemy 2.0 opslag (PostgreSQL in Replit / SQLite lokaal)
    - Cryptografisch geketende SHA-256 audit trail per tenant
    - Hybride AI Risk & Prompt-Injection Guardrails
    - HMAC-SHA256 Outbound Webhooks
    - Realtime Observability Metrics
    """

    def __init__(self, db: Optional[DatabaseManager] = None, enable_webhooks: bool = False):
        self.db = db or DatabaseManager(database_url="sqlite:///:memory:")
        self.analyzer = AIRiskAnalyzer()
        self.webhook_dispatcher = WebhookDispatcher(self.db)
        self.enable_webhooks = enable_webhooks
        self._ensure_default_tenants()

    # ------------------------------------------------------------------
    # Tenant Management (Level 5 Multi-Tenancy)
    # ------------------------------------------------------------------
    def _ensure_default_tenants(self) -> None:
        with self.db.session() as session:
            if not session.get(TenantRow, DEFAULT_TENANT_ID):
                session.add(
                    TenantRow(
                        id=DEFAULT_TENANT_ID,
                        slug=DEFAULT_TENANT_ID,
                        name="Default Enterprise Workspace",
                        plan="enterprise",
                        max_auto_approve_amount=10000.0,
                    )
                )
                session.add(
                    UserRow(
                        id=str(uuid.uuid4()),
                        tenant_id=DEFAULT_TENANT_ID,
                        email="admin@enterprise.local",
                        full_name="Philippe Godfroy",
                        role="ADMIN",
                    )
                )
                session.commit()

    def ensure_tenant(self, tenant_id: str, name: Optional[str] = None, plan: str = "enterprise", max_auto_approve_amount: float = 10000.0) -> TenantDetail:
        slug = tenant_id.strip().lower() or DEFAULT_TENANT_ID
        with self.db.session() as session:
            row = session.get(TenantRow, slug)
            if not row:
                row = TenantRow(
                    id=slug,
                    slug=slug,
                    name=name or f"Tenant {slug.upper()}",
                    plan=plan,
                    max_auto_approve_amount=max_auto_approve_amount,
                )
                session.add(row)
                session.commit()
                session.refresh(row)
            return TenantDetail(
                id=row.id,
                slug=row.slug,
                name=row.name,
                plan=row.plan,
                max_auto_approve_amount=row.max_auto_approve_amount,
                created_at=row.created_at,
            )

    def create_tenant(self, slug: str, name: str, plan: str = "enterprise", max_auto_approve_amount: float = 10000.0, actor_id: str = "SYSTEM") -> TenantDetail:
        normalized = slug.strip().lower()
        with self.db.session() as session:
            existing = session.get(TenantRow, normalized)
            if existing:
                raise ValueError(f"Tenant '{normalized}' bestaat al.")
            row = TenantRow(
                id=normalized,
                slug=normalized,
                name=name,
                plan=plan,
                max_auto_approve_amount=max_auto_approve_amount,
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            detail = TenantDetail(
                id=row.id,
                slug=row.slug,
                name=row.name,
                plan=row.plan,
                max_auto_approve_amount=row.max_auto_approve_amount,
                created_at=row.created_at,
            )
        self.log_audit("TENANT", normalized, "CREATE", actor_id, None, detail.model_dump(mode="json"), tenant_id=normalized)
        return detail

    def list_tenants(self) -> List[TenantDetail]:
        with self.db.session() as session:
            rows = session.query(TenantRow).order_by(TenantRow.created_at.asc()).all()
            return [
                TenantDetail(
                    id=r.id,
                    slug=r.slug,
                    name=r.name,
                    plan=r.plan,
                    max_auto_approve_amount=r.max_auto_approve_amount,
                    created_at=r.created_at,
                )
                for r in rows
            ]

    # ------------------------------------------------------------------
    # Convenience properties (backward compatibility with v1 tests)
    # ------------------------------------------------------------------
    @property
    def workflows(self) -> Dict[str, Dict[str, Any]]:
        return {w.id: w.model_dump(mode="json") for w in self.list_workflows(tenant_id=DEFAULT_TENANT_ID)}

    @property
    def runs(self) -> Dict[str, WorkflowRunDetail]:
        return {r.id: r for r in self.list_runs(tenant_id=DEFAULT_TENANT_ID)}

    @property
    def audit_logs(self) -> List[Dict[str, Any]]:
        return [a.model_dump(mode="json") for a in self.get_audit_logs(tenant_id=DEFAULT_TENANT_ID)]

    # ------------------------------------------------------------------
    # Hash-Chained SHA-256 Audit Trail
    # ------------------------------------------------------------------
    @staticmethod
    def _compute_checksum(
        tenant_id: str,
        seq: int,
        entity_type: str,
        entity_id: str,
        action: str,
        actor_id: str,
        prev_state: Any,
        new_state: Any,
        prev_checksum: str,
        timestamp: str,
    ) -> str:
        canonical = {
            "tenant_id": tenant_id,
            "seq": seq,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "action": action,
            "actor_id": actor_id,
            "prev_state": prev_state,
            "new_state": new_state,
            "prev_checksum": prev_checksum,
            "timestamp": timestamp,
        }
        raw = json.dumps(canonical, default=str, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def log_audit(
        self,
        entity_type: str,
        entity_id: str,
        action: str,
        actor_id: str,
        prev_state: Any,
        new_state: Any,
        tenant_id: str = DEFAULT_TENANT_ID,
    ) -> AuditLogEntry:
        self.ensure_tenant(tenant_id)
        timestamp = datetime.now(timezone.utc).isoformat()
        with self.db.session() as session:
            last = (
                session.query(AuditLogRow)
                .filter(AuditLogRow.tenant_id == tenant_id)
                .order_by(AuditLogRow.seq.desc())
                .first()
            )
            seq = (last.seq + 1) if last else 1
            prev_checksum = last.checksum if last else GENESIS_CHECKSUM

            # Normaliseer states via JSON round-trip zodat verificatie exact identiek is
            prev_norm = json.loads(json.dumps(prev_state, default=str)) if prev_state is not None else None
            new_norm = json.loads(json.dumps(new_state, default=str)) if new_state is not None else None

            checksum = self._compute_checksum(
                tenant_id=tenant_id,
                seq=seq,
                entity_type=entity_type,
                entity_id=entity_id,
                action=action,
                actor_id=actor_id,
                prev_state=prev_norm,
                new_state=new_norm,
                prev_checksum=prev_checksum,
                timestamp=timestamp,
            )

            row = AuditLogRow(
                id=str(uuid.uuid4()),
                tenant_id=tenant_id,
                seq=seq,
                entity_type=entity_type,
                entity_id=entity_id,
                action=action,
                actor_id=actor_id,
                prev_state_json=json.dumps(prev_norm, sort_keys=True) if prev_norm is not None else None,
                new_state_json=json.dumps(new_norm, sort_keys=True) if new_norm is not None else None,
                prev_checksum=prev_checksum,
                checksum=checksum,
                timestamp=timestamp,
            )
            session.add(row)
            session.commit()

            return AuditLogEntry(
                id=row.id,
                tenant_id=row.tenant_id,
                seq=row.seq,
                entity_type=row.entity_type,
                entity_id=row.entity_id,
                action=row.action,
                actor_id=row.actor_id,
                prev_state=prev_norm,
                new_state=new_norm,
                prev_checksum=row.prev_checksum,
                checksum=row.checksum,
                timestamp=row.timestamp,
            )

    def get_audit_logs(self, tenant_id: str = DEFAULT_TENANT_ID, limit: Optional[int] = None) -> List[AuditLogEntry]:
        with self.db.session() as session:
            q = session.query(AuditLogRow).filter(AuditLogRow.tenant_id == tenant_id).order_by(AuditLogRow.seq.asc())
            rows = q.all()
            if limit is not None and limit > 0:
                rows = rows[-limit:]
            return [
                AuditLogEntry(
                    id=r.id,
                    tenant_id=r.tenant_id,
                    seq=r.seq,
                    entity_type=r.entity_type,
                    entity_id=r.entity_id,
                    action=r.action,
                    actor_id=r.actor_id,
                    prev_state=json.loads(r.prev_state_json) if r.prev_state_json else None,
                    new_state=json.loads(r.new_state_json) if r.new_state_json else None,
                    prev_checksum=r.prev_checksum,
                    checksum=r.checksum,
                    timestamp=r.timestamp,
                )
                for r in rows
            ]

    def verify_audit_chain(self, tenant_id: str = DEFAULT_TENANT_ID) -> AuditVerificationResult:
        entries = self.get_audit_logs(tenant_id=tenant_id)
        if not entries:
            return AuditVerificationResult(
                tenant_id=tenant_id,
                valid=True,
                checked_entries=0,
                head_checksum=None,
                detail="Geen audit-entries aanwezig voor deze tenant.",
            )

        expected_prev = GENESIS_CHECKSUM
        for entry in entries:
            if entry.prev_checksum != expected_prev:
                return AuditVerificationResult(
                    tenant_id=tenant_id,
                    valid=False,
                    checked_entries=entry.seq,
                    head_checksum=entry.checksum,
                    broken_at_seq=entry.seq,
                    detail=f"Ketenbreuk gedetecteerd bij seq={entry.seq}: prev_checksum komt niet overeen.",
                )
            recomputed = self._compute_checksum(
                tenant_id=entry.tenant_id,
                seq=entry.seq,
                entity_type=entry.entity_type,
                entity_id=entry.entity_id,
                action=entry.action,
                actor_id=entry.actor_id,
                prev_state=entry.prev_state,
                new_state=entry.new_state,
                prev_checksum=entry.prev_checksum,
                timestamp=entry.timestamp,
            )
            if recomputed != entry.checksum:
                return AuditVerificationResult(
                    tenant_id=tenant_id,
                    valid=False,
                    checked_entries=entry.seq,
                    head_checksum=entry.checksum,
                    broken_at_seq=entry.seq,
                    detail=f"Integriteitsfout gedetecteerd bij seq={entry.seq}: SHA-256 checksum gemanipuleerd.",
                )
            expected_prev = entry.checksum

        return AuditVerificationResult(
            tenant_id=tenant_id,
            valid=True,
            checked_entries=len(entries),
            head_checksum=entries[-1].checksum,
            detail=f"Alle {len(entries)} audit-entries cryptografisch geverifieerd zonder breuken.",
        )

    def export_audit_jsonl(self, tenant_id: str = DEFAULT_TENANT_ID) -> str:
        entries = self.get_audit_logs(tenant_id=tenant_id)
        return "\n".join(json.dumps(e.model_dump(mode="json"), sort_keys=True) for e in entries)

    # ------------------------------------------------------------------
    # Workflows CRUD
    # ------------------------------------------------------------------
    def register_workflow(
        self,
        title: str,
        description: str,
        category: str,
        requires_approval: bool = True,
        config_data: Optional[Dict[str, Any]] = None,
        *,
        config: Optional[Dict[str, Any]] = None,
        risk_threshold: float = 0.50,
        tenant_id: str = DEFAULT_TENANT_ID,
        created_by: str = "SYSTEM",
    ) -> str:
        self.ensure_tenant(tenant_id)
        wf_id = str(uuid.uuid4())
        merged_config = config if config is not None else (config_data or {})
        now = datetime.now(timezone.utc)
        with self.db.session() as session:
            row = WorkflowRow(
                id=wf_id,
                tenant_id=tenant_id,
                title=title,
                description=description,
                category=category,
                requires_approval=requires_approval,
                risk_threshold=risk_threshold,
                is_active=True,
                config_json=json.dumps(merged_config),
                created_by=created_by,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            session.commit()

        wf_detail = self.get_workflow(wf_id, tenant_id=tenant_id)
        self.log_audit(
            "WORKFLOW",
            wf_id,
            "CREATE",
            created_by,
            None,
            wf_detail.model_dump(mode="json") if wf_detail else {"id": wf_id},
            tenant_id=tenant_id,
        )
        return wf_id

    def get_workflow(self, workflow_id: str, tenant_id: str = DEFAULT_TENANT_ID) -> Optional[WorkflowDetail]:
        with self.db.session() as session:
            r = (
                session.query(WorkflowRow)
                .filter(WorkflowRow.id == workflow_id, WorkflowRow.tenant_id == tenant_id)
                .first()
            )
            if not r:
                return None
            return WorkflowDetail(
                id=r.id,
                tenant_id=r.tenant_id,
                title=r.title,
                description=r.description,
                category=r.category,
                requires_approval=r.requires_approval,
                risk_threshold=r.risk_threshold,
                is_active=r.is_active,
                config=json.loads(r.config_json or "{}"),
                created_by=r.created_by,
                created_at=r.created_at,
            )

    def list_workflows(self, tenant_id: str = DEFAULT_TENANT_ID) -> List[WorkflowDetail]:
        with self.db.session() as session:
            rows = (
                session.query(WorkflowRow)
                .filter(WorkflowRow.tenant_id == tenant_id)
                .order_by(WorkflowRow.created_at.asc())
                .all()
            )
            return [
                WorkflowDetail(
                    id=r.id,
                    tenant_id=r.tenant_id,
                    title=r.title,
                    description=r.description,
                    category=r.category,
                    requires_approval=r.requires_approval,
                    risk_threshold=r.risk_threshold,
                    is_active=r.is_active,
                    config=json.loads(r.config_json or "{}"),
                    created_by=r.created_by,
                    created_at=r.created_at,
                )
                for r in rows
            ]

    # ------------------------------------------------------------------
    # Risk Assessment & Run Execution (HITL State Machine)
    # ------------------------------------------------------------------
    def assess_risk(self, payload: Dict[str, Any], max_auto_approve_amount: float = 10000.0) -> float:
        return self.analyzer.analyze(payload, max_auto_approve_amount=max_auto_approve_amount).score

    def _hydrate_run(self, session, r: WorkflowRunRow) -> WorkflowRunDetail:
        step_rows = (
            session.query(StepExecutionRow)
            .filter(StepExecutionRow.run_id == r.id)
            .order_by(StepExecutionRow.step_number.asc())
            .all()
        )
        steps = [
            StepExecutionRecord(
                step_number=s.step_number,
                step_name=s.step_name,
                step_type=StepType(s.step_type),
                status=s.status,
                latency_ms=s.latency_ms,
                token_usage_in=s.token_usage_in,
                token_usage_out=s.token_usage_out,
                result=json.loads(s.result_json) if s.result_json else None,
            )
            for s in step_rows
        ]
        return WorkflowRunDetail(
            id=r.id,
            tenant_id=r.tenant_id,
            workflow_id=r.workflow_id,
            triggered_by=r.triggered_by,
            status=RunStatus(r.status),
            risk_score=r.risk_score,
            risk_factors=json.loads(r.risk_factors_json or "[]"),
            ai_provider=r.ai_provider,
            input_payload=json.loads(r.input_payload_json),
            output_result=json.loads(r.output_result_json) if r.output_result_json else None,
            steps=steps,
            created_at=r.started_at,
            completed_at=r.completed_at,
        )

    def get_run(self, run_id: str, tenant_id: str = DEFAULT_TENANT_ID) -> Optional[WorkflowRunDetail]:
        with self.db.session() as session:
            r = (
                session.query(WorkflowRunRow)
                .filter(WorkflowRunRow.id == run_id, WorkflowRunRow.tenant_id == tenant_id)
                .first()
            )
            if not r:
                return None
            return self._hydrate_run(session, r)

    def list_runs(self, tenant_id: str = DEFAULT_TENANT_ID, status: Optional[str] = None) -> List[WorkflowRunDetail]:
        with self.db.session() as session:
            q = session.query(WorkflowRunRow).filter(WorkflowRunRow.tenant_id == tenant_id)
            if status:
                q = q.filter(WorkflowRunRow.status == status.upper())
            rows = q.order_by(WorkflowRunRow.started_at.asc()).all()
            return [self._hydrate_run(session, r) for r in rows]

    def trigger_run(
        self,
        workflow_id: str,
        user_id: str,
        input_payload: Dict[str, Any],
        tenant_id: str = DEFAULT_TENANT_ID,
    ) -> WorkflowRunDetail:
        tenant = self.ensure_tenant(tenant_id)
        wf = self.get_workflow(workflow_id, tenant_id=tenant_id)
        if not wf:
            raise ValueError(f"Workflow {workflow_id} bestaat niet binnen tenant '{tenant_id}'.")

        run_id = str(uuid.uuid4())
        assessment = self.analyzer.analyze(input_payload, max_auto_approve_amount=tenant.max_auto_approve_amount)
        needs_approval = wf.requires_approval or assessment.score >= wf.risk_threshold or assessment.guardrail.flagged
        initial_status = RunStatus.NEEDS_APPROVAL if needs_approval else RunStatus.APPROVED
        now = datetime.now(timezone.utc)

        with self.db.session() as session:
            run_row = WorkflowRunRow(
                id=run_id,
                tenant_id=tenant_id,
                workflow_id=workflow_id,
                triggered_by=user_id,
                status=initial_status.value,
                risk_score=assessment.score,
                risk_factors_json=json.dumps(assessment.factors),
                ai_provider=assessment.provider,
                input_payload_json=json.dumps(input_payload, default=str),
                output_result_json=None,
                started_at=now,
            )
            session.add(run_row)

            # Stap 1: AI Intent, Impact & Security Guardrail Analysis
            step1 = StepExecutionRow(
                id=str(uuid.uuid4()),
                run_id=run_id,
                step_number=1,
                step_name="AI Intent, Risk & Guardrail Analysis",
                step_type=StepType.SECURITY_GUARDRAIL.value if assessment.guardrail.flagged else StepType.AI_REASONING.value,
                status="COMPLETED",
                latency_ms=assessment.latency_ms,
                token_usage_in=assessment.token_usage_in,
                token_usage_out=assessment.token_usage_out,
                result_json=json.dumps(
                    {
                        "inferred_intent": assessment.inferred_intent,
                        "risk_calculated": assessment.score,
                        "risk_level": assessment.level,
                        "guardrail_flagged": assessment.guardrail.flagged,
                        "factors": assessment.factors,
                        "provider": assessment.provider,
                    }
                ),
            )
            session.add(step1)

            if needs_approval:
                session.add(
                    ApprovalRequestRow(
                        id=str(uuid.uuid4()),
                        tenant_id=tenant_id,
                        run_id=run_id,
                        decision="PENDING",
                    )
                )

            session.commit()
            run_detail = self._hydrate_run(session, run_row)

        if assessment.guardrail.flagged:
            self.log_audit(
                "SECURITY_GUARDRAIL",
                run_id,
                "SECURITY_ALERT",
                user_id,
                None,
                {"severity": assessment.guardrail.severity, "findings": assessment.guardrail.findings},
                tenant_id=tenant_id,
            )
            if self.enable_webhooks:
                self.webhook_dispatcher.dispatch(
                    tenant_id,
                    "security.alert",
                    {"run_id": run_id, "findings": assessment.guardrail.findings, "risk_score": assessment.score},
                )

        self.log_audit(
            "WORKFLOW_RUN",
            run_id,
            "TRIGGER",
            user_id,
            None,
            run_detail.model_dump(mode="json"),
            tenant_id=tenant_id,
        )

        if self.enable_webhooks:
            self.webhook_dispatcher.dispatch(
                tenant_id,
                "run.needs_approval" if needs_approval else "run.triggered",
                {"run_id": run_id, "workflow_id": workflow_id, "status": run_detail.status.value, "risk_score": run_detail.risk_score},
            )

        if not needs_approval:
            return self._execute_run(run_id, tenant_id=tenant_id)

        return run_detail

    def record_decision(
        self,
        run_id: str,
        reviewer_id: str,
        decision: str,
        reason: Optional[str] = None,
        tenant_id: str = DEFAULT_TENANT_ID,
    ) -> WorkflowRunDetail:
        normalized_decision = decision.upper()
        if normalized_decision not in {"APPROVED", "REJECTED"}:
            raise ValueError(f"Ongeldige beslissing: {decision}")

        with self.db.session() as session:
            run_row = (
                session.query(WorkflowRunRow)
                .filter(WorkflowRunRow.id == run_id, WorkflowRunRow.tenant_id == tenant_id)
                .first()
            )
            if not run_row:
                raise ValueError(f"Run {run_id} niet gevonden binnen tenant '{tenant_id}'.")
            if run_row.status != RunStatus.NEEDS_APPROVAL.value:
                raise ValueError(f"Run {run_id} wacht niet op goedkeuring (huidige status: {run_row.status}).")

            if config.strict_four_eyes and reviewer_id == run_row.triggered_by:
                raise ValueError("Four-Eyes beleid: de indiener mag een eigen verzoek niet zelf fiatteren.")

            prev_status = run_row.status
            now = datetime.now(timezone.utc)

            approval = (
                session.query(ApprovalRequestRow)
                .filter(ApprovalRequestRow.run_id == run_id, ApprovalRequestRow.tenant_id == tenant_id)
                .order_by(ApprovalRequestRow.created_at.desc())
                .first()
            )
            if approval:
                approval.decision = normalized_decision
                approval.reviewer_id = reviewer_id
                approval.reason = reason
                approval.reviewed_at = now

            if normalized_decision == "APPROVED":
                run_row.status = RunStatus.APPROVED.value
                session.commit()
            else:
                run_row.status = RunStatus.REJECTED.value
                run_row.completed_at = now
                run_row.output_result_json = json.dumps(
                    {"error": "Afgekeurd door menselijke reviewer", "reason": reason, "reviewer_id": reviewer_id}
                )
                session.commit()
                rejected_detail = self._hydrate_run(session, run_row)

        if normalized_decision == "APPROVED":
            self.log_audit(
                "APPROVAL",
                run_id,
                "APPROVE",
                reviewer_id,
                {"status": prev_status},
                {"status": "APPROVED", "reason": reason},
                tenant_id=tenant_id,
            )
            if self.enable_webhooks:
                self.webhook_dispatcher.dispatch(
                    tenant_id, "run.approved", {"run_id": run_id, "reviewer_id": reviewer_id, "reason": reason}
                )
            return self._execute_run(run_id, tenant_id=tenant_id)
        else:
            self.log_audit(
                "APPROVAL",
                run_id,
                "REJECT",
                reviewer_id,
                {"status": prev_status},
                {"status": "REJECTED", "reason": reason},
                tenant_id=tenant_id,
            )
            if self.enable_webhooks:
                self.webhook_dispatcher.dispatch(
                    tenant_id, "run.rejected", {"run_id": run_id, "reviewer_id": reviewer_id, "reason": reason}
                )
            return rejected_detail

    def _execute_run(self, run_id: str, tenant_id: str = DEFAULT_TENANT_ID) -> WorkflowRunDetail:
        start = time.perf_counter()
        with self.db.session() as session:
            run_row = (
                session.query(WorkflowRunRow)
                .filter(WorkflowRunRow.id == run_id, WorkflowRunRow.tenant_id == tenant_id)
                .first()
            )
            if not run_row:
                raise ValueError(f"Run {run_id} niet gevonden.")

            run_row.status = RunStatus.EXECUTING.value
            session.flush()

            latency_ms = max(35, int((time.perf_counter() - start) * 1000) + 42)
            step2 = StepExecutionRow(
                id=str(uuid.uuid4()),
                run_id=run_id,
                step_number=2,
                step_name="Enterprise Execution Connector",
                step_type=StepType.API_CALL.value,
                status="COMPLETED",
                latency_ms=latency_ms,
                token_usage_in=0,
                token_usage_out=0,
                result_json=json.dumps(
                    {
                        "status": "SUCCESS",
                        "records_updated": 1,
                        "target": "Enterprise ERP Connector",
                        "tenant_id": tenant_id,
                    }
                ),
            )
            session.add(step2)

            run_row.status = RunStatus.COMPLETED.value
            run_row.completed_at = datetime.now(timezone.utc)
            run_row.output_result_json = json.dumps(
                {
                    "execution_status": "SUCCESS",
                    "message": "Workflow succesvol en conform governance uitgevoerd.",
                    "steps_executed": 2,
                }
            )
            session.commit()
            completed_detail = self._hydrate_run(session, run_row)

        self.log_audit(
            "WORKFLOW_RUN",
            run_id,
            "COMPLETE",
            "SYSTEM",
            {"status": "APPROVED"},
            completed_detail.model_dump(mode="json"),
            tenant_id=tenant_id,
        )
        if self.enable_webhooks:
            self.webhook_dispatcher.dispatch(
                tenant_id,
                "run.completed",
                {"run_id": run_id, "status": "COMPLETED", "steps_executed": len(completed_detail.steps)},
            )
        return completed_detail

    # ------------------------------------------------------------------
    # Webhooks Management (Level 3 External Integrations)
    # ------------------------------------------------------------------
    def register_webhook(
        self,
        name: str,
        url: str,
        events: List[str],
        secret: Optional[str] = None,
        tenant_id: str = DEFAULT_TENANT_ID,
        actor_id: str = "SYSTEM",
    ) -> WebhookDetail:
        self.ensure_tenant(tenant_id)
        safe_url = validate_webhook_url(url)
        wh_id = str(uuid.uuid4())
        signing_secret = secret or f"whsec_{secrets.token_hex(16)}"

        with self.db.session() as session:
            row = WebhookRow(
                id=wh_id,
                tenant_id=tenant_id,
                name=name,
                url=safe_url,
                secret=signing_secret,
                events_json=json.dumps(events),
                is_active=True,
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            detail = WebhookDetail(
                id=row.id,
                tenant_id=row.tenant_id,
                name=row.name,
                url=row.url,
                events=events,
                is_active=row.is_active,
                last_status_code=row.last_status_code,
                last_delivered_at=row.last_delivered_at,
                created_at=row.created_at,
            )

        self.log_audit("WEBHOOK", wh_id, "CREATE", actor_id, None, detail.model_dump(mode="json"), tenant_id=tenant_id)
        return detail

    def list_webhooks(self, tenant_id: str = DEFAULT_TENANT_ID) -> List[WebhookDetail]:
        with self.db.session() as session:
            rows = (
                session.query(WebhookRow)
                .filter(WebhookRow.tenant_id == tenant_id)
                .order_by(WebhookRow.created_at.asc())
                .all()
            )
            return [
                WebhookDetail(
                    id=r.id,
                    tenant_id=r.tenant_id,
                    name=r.name,
                    url=r.url,
                    events=json.loads(r.events_json or "[]"),
                    is_active=r.is_active,
                    last_status_code=r.last_status_code,
                    last_delivered_at=r.last_delivered_at,
                    created_at=r.created_at,
                )
                for r in rows
            ]

    def test_webhooks(self, tenant_id: str = DEFAULT_TENANT_ID, dry_run: bool = True) -> List[Dict[str, Any]]:
        return self.webhook_dispatcher.dispatch(
            tenant_id=tenant_id,
            event="run.triggered",
            payload={"test": True, "message": "Enterprise AI Workflow Manager HMAC webhook ping"},
            dry_run=dry_run,
        )

    # ------------------------------------------------------------------
    # Observability & Telemetry (Level 4)
    # ------------------------------------------------------------------
    def get_metrics(self, tenant_id: str = DEFAULT_TENANT_ID) -> Dict[str, Any]:
        with self.db.session() as session:
            wf_count = session.query(func.count(WorkflowRow.id)).filter(WorkflowRow.tenant_id == tenant_id).scalar() or 0
            runs = session.query(WorkflowRunRow).filter(WorkflowRunRow.tenant_id == tenant_id).all()
            run_ids = [r.id for r in runs]
            audit_count = session.query(func.count(AuditLogRow.id)).filter(AuditLogRow.tenant_id == tenant_id).scalar() or 0
            webhook_count = session.query(func.count(WebhookRow.id)).filter(WebhookRow.tenant_id == tenant_id).scalar() or 0
            tenant_count = session.query(func.count(TenantRow.id)).scalar() or 0

            steps = (
                session.query(StepExecutionRow).filter(StepExecutionRow.run_id.in_(run_ids)).all()
                if run_ids
                else []
            )

        status_breakdown: Dict[str, int] = {}
        for r in runs:
            status_breakdown[r.status] = status_breakdown.get(r.status, 0) + 1

        avg_risk = round(sum(r.risk_score for r in runs) / len(runs), 3) if runs else 0.0
        total_tokens_in = sum(s.token_usage_in for s in steps)
        total_tokens_out = sum(s.token_usage_out for s in steps)
        avg_latency_ms = round(sum(s.latency_ms for s in steps) / len(steps), 1) if steps else 0.0
        completed = status_breakdown.get("COMPLETED", 0)
        rejected = status_breakdown.get("REJECTED", 0)
        decided = completed + rejected
        approval_rate = round((completed / decided) * 100, 1) if decided > 0 else 100.0

        return {
            "tenant_id": tenant_id,
            "total_tenants": tenant_count,
            "database_backend": self.db.backend_name,
            "llm_provider": config.active_llm_provider(),
            "workflows_count": wf_count,
            "runs_count": len(runs),
            "pending_approvals": status_breakdown.get("NEEDS_APPROVAL", 0),
            "status_breakdown": status_breakdown,
            "average_risk_score": avg_risk,
            "approval_rate_pct": approval_rate,
            "total_tokens_in": total_tokens_in,
            "total_tokens_out": total_tokens_out,
            "average_step_latency_ms": avg_latency_ms,
            "audit_events_count": audit_count,
            "active_webhooks_count": webhook_count,
        }
