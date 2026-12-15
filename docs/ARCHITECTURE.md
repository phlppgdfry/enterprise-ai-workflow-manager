# 🏛️ Architectuur & Systeemontwerp: Enterprise AI Workflow Manager v2.0

## 1. Doel & Context

De **Enterprise AI Workflow Manager** is een multi-tenant, productieklare webapplicatie en AI-governance workflow-engine die bedrijfsverzoeken omzet in veilige, cryptografisch traceerbare werkstromen met **Human-in-the-Loop (HITL)** fiattering.

```mermaid
flowchart TD
    Inflow["Bedrijfsverzoek / MCP Client"] --> Middleware["Rate Limiter & Security Headers"]
    Middleware --> Auth["Multi-Tenant & RBAC Guard"]
    Auth --> Guardrails["Prompt-Injection & Payload Guardrails"]
    Guardrails --> AIEngine["Hybrid AI Risk & Intent Analyzer"]
    AIEngine --> Decision{"Goedkeuring vereist?"}
    Decision -- Ja --> Queue["Human-in-the-Loop Review Queue"]
    Queue --> Reviewer["Admin Reviewer"]
    Reviewer -- APPROVED --> Exec["Validated Execution Connector"]
    Reviewer -- REJECTED --> Rejected["Status: REJECTED"]
    Decision -- Nee --> Exec
    Exec --> DB[("SQLAlchemy 2.0: PostgreSQL / SQLite")]
    Exec --> Audit[("Hash-Chained SHA-256 Audit Trail")]
    Exec --> Hooks["HMAC-SHA256 Webhook Dispatcher"]
```

---

## 2. Geïmplementeerde Componenten (100% Geverifieerd)

### A. Multi-Tenant Persistente Datalaag (`backend/database.py`)
- **SQLAlchemy 2.0 ORM** met automatische detectie van Replit PostgreSQL (`DATABASE_URL`) en zero-config SQLite fallback voor lokaal gebruik en geïsoleerde unit tests.
- 8 relationele tabellen: `tenants`, `users`, `workflows`, `workflow_runs`, `step_executions`, `approval_requests`, `webhooks`, `audit_logs`.
- Volledige isolatie op `tenant_id` via de `X-Tenant-ID` header.

### B. Beveiliging, RBAC & Guardrails (`backend/security.py`, `backend/guardrails.py`, `backend/middleware.py`)
- **RBAC Rollenmatrix:** `ADMIN`, `OPERATOR`, `AUDITOR`, `VIEWER` afgedwongen op elk API-endpoint (`403 Forbidden` bij ontbrekende permissie).
- **Optionele API Key (`API_KEY`)** en **Four-Eyes Principle (`STRICT_FOUR_EYES`)**.
- **Prompt-Injection & Injectie Guardrails:** Detecteert instruction overrides, approval-bypass pogingen, secret-exfiltratie, XSS en SQLi — verhoogt direct risicoscore (`>= 0.90`), forceert menselijke review en logt een `SECURITY_ALERT`.
- **Sliding-Window Rate Limiter** (`RATE_LIMIT_RPM`) met `X-Request-ID`, `X-Process-Time-Ms`, `X-RateLimit-*` en security headers.

### C. Hybride AI Analyzer & Externe Integraties (`backend/ai_analyzer.py`, `backend/webhooks.py`)
- Laadt gestructureerde instructies uit `prompts/risk_assessment.md`.
- Combineert deterministische governance-regels met optionele live LLM-verrijking (`OPENAI_API_KEY` of `ANTHROPIC_API_KEY` + `ENABLE_LIVE_LLM=true`).
- **HMAC-SHA256 Outbound Webhooks** met SSRF-beveiliging en dry-run verificatie.

### D. Tamper-Evident SHA-256 Hash-Chain & Observability (`backend/engine.py`)
- Elke audit-entry per tenant ketent via `prev_checksum -> checksum` vanaf `GENESIS`.
- Cryptografische ketenverificatie via `GET /api/audit-logs/verify` en JSONL-export via `GET /api/audit-logs/export`.
- Live KPI-, token- en latency-metrics via `GET /api/metrics`.

### E. Model Context Protocol Server (`backend/mcp_server.py`)
- Volledig **JSON-RPC 2.0 MCP endpoint (`POST /mcp`)** met `initialize`, `tools/list`, `tools/call`, `resources/list`, `resources/read` plus REST endpoints (`/mcp/tools`, `/mcp/execute`).
- 6 governance-tools direct aanroepbaar vanuit externe AI-agents en de ingebouwde UI Playground.

### F. Interactieve Governance Console (`frontend/index.html`)
- XSS-veilige dark-mode UI met Tenant Switcher, RBAC Role Switcher, preset test-payloads, live step-traces, SHA-256 chain verifier, MCP 2.0 Playground, Webhook manager en Replit Level 1–5 Readiness dashboard.
