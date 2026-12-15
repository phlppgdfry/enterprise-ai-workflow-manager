-- ====================================================================
-- Enterprise AI Workflow Manager v2.0: PostgreSQL Multi-Tenant Schema
-- Ondersteunt Multi-Tenancy, RBAC, Persistente Workflows, HITL,
-- HMAC Webhooks en Cryptografisch Geketende SHA-256 Audit Trails
-- ====================================================================

CREATE TABLE IF NOT EXISTS tenants (
    id VARCHAR(64) PRIMARY KEY,
    slug VARCHAR(64) UNIQUE NOT NULL,
    name VARCHAR(150) NOT NULL,
    plan VARCHAR(50) NOT NULL DEFAULT 'enterprise',
    max_auto_approve_amount DOUBLE PRECISION NOT NULL DEFAULT 10000.0,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(64) PRIMARY KEY,
    tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    email VARCHAR(255) NOT NULL,
    full_name VARCHAR(255) NOT NULL,
    role VARCHAR(50) NOT NULL CHECK (role IN ('ADMIN', 'OPERATOR', 'AUDITOR', 'VIEWER')),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_users_tenant_email UNIQUE (tenant_id, email)
);

CREATE TABLE IF NOT EXISTS workflows (
    id VARCHAR(64) PRIMARY KEY,
    tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    title VARCHAR(255) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    category VARCHAR(100) NOT NULL,
    requires_approval BOOLEAN NOT NULL DEFAULT TRUE,
    risk_threshold DOUBLE PRECISION NOT NULL DEFAULT 0.50,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    config_json TEXT NOT NULL DEFAULT '{}',
    created_by VARCHAR(120) NOT NULL DEFAULT 'SYSTEM',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS workflow_runs (
    id VARCHAR(64) PRIMARY KEY,
    tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    workflow_id VARCHAR(64) NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    triggered_by VARCHAR(120) NOT NULL,
    status VARCHAR(50) NOT NULL CHECK (
        status IN ('SUBMITTED', 'ANALYZING', 'NEEDS_APPROVAL', 'APPROVED', 'REJECTED', 'EXECUTING', 'COMPLETED', 'FAILED')
    ),
    risk_score DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    risk_factors_json TEXT NOT NULL DEFAULT '[]',
    ai_provider VARCHAR(80) NOT NULL DEFAULT 'deterministic-policy-engine',
    input_payload_json TEXT NOT NULL,
    output_result_json TEXT,
    started_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP WITH TIME ZONE
);

CREATE TABLE IF NOT EXISTS step_executions (
    id VARCHAR(64) PRIMARY KEY,
    run_id VARCHAR(64) NOT NULL REFERENCES workflow_runs(id) ON DELETE CASCADE,
    step_number INT NOT NULL,
    step_name VARCHAR(150) NOT NULL,
    step_type VARCHAR(50) NOT NULL CHECK (
        step_type IN ('AI_REASONING', 'API_CALL', 'DATABASE_MUTATION', 'USER_PROMPT', 'SECURITY_GUARDRAIL')
    ),
    status VARCHAR(50) NOT NULL,
    result_json TEXT,
    token_usage_in INT NOT NULL DEFAULT 0,
    token_usage_out INT NOT NULL DEFAULT 0,
    latency_ms INT NOT NULL DEFAULT 0,
    executed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS approval_requests (
    id VARCHAR(64) PRIMARY KEY,
    tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    run_id VARCHAR(64) NOT NULL REFERENCES workflow_runs(id) ON DELETE CASCADE,
    decision VARCHAR(50) NOT NULL DEFAULT 'PENDING' CHECK (decision IN ('PENDING', 'APPROVED', 'REJECTED', 'EXPIRED')),
    reviewer_id VARCHAR(120),
    reason TEXT,
    reviewed_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS webhooks (
    id VARCHAR(64) PRIMARY KEY,
    tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name VARCHAR(120) NOT NULL,
    url VARCHAR(500) NOT NULL,
    secret VARCHAR(255) NOT NULL,
    events_json TEXT NOT NULL DEFAULT '[]',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_status_code INT,
    last_delivered_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id VARCHAR(64) PRIMARY KEY,
    tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    seq INT NOT NULL,
    entity_type VARCHAR(100) NOT NULL,
    entity_id VARCHAR(64) NOT NULL,
    action VARCHAR(100) NOT NULL,
    actor_id VARCHAR(120) NOT NULL,
    prev_state_json TEXT,
    new_state_json TEXT,
    prev_checksum VARCHAR(64) NOT NULL,
    checksum VARCHAR(64) NOT NULL,
    timestamp VARCHAR(64) NOT NULL,
    CONSTRAINT uq_audit_tenant_seq UNIQUE (tenant_id, seq)
);

CREATE INDEX IF NOT EXISTS idx_workflow_runs_tenant_status ON workflow_runs(tenant_id, status);
CREATE INDEX IF NOT EXISTS idx_step_executions_run ON step_executions(run_id);
CREATE INDEX IF NOT EXISTS idx_approval_requests_run ON approval_requests(run_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_entity ON audit_logs(tenant_id, entity_type, entity_id);
