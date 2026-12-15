# Enterprise AI Workflow Manager (`replit.md`)

## Overview
Multi-tenant Human-in-the-Loop (HITL) AI workflow orchestrator built with Python 3.12, FastAPI, SQLAlchemy 2.0 (Replit PostgreSQL with automatic SQLite fallback), RBAC, prompt-injection guardrails, hash-chained SHA-256 audit logs, HMAC-SHA256 webhooks, and a JSON-RPC 2.0 Model Context Protocol (MCP) server.

## Architecture
- `main.py`: Uvicorn entrypoint bound to `0.0.0.0:${PORT:-5000}` for Replit Webview & CloudRun.
- `backend/api.py`: FastAPI REST API + observability + certification readiness endpoints.
- `backend/engine.py`: Persistent multi-tenant workflow state machine and SHA-256 hash-chained audit trail.
- `backend/database.py`: SQLAlchemy 2.0 ORM models (`tenants`, `users`, `workflows`, `workflow_runs`, `step_executions`, `approval_requests`, `webhooks`, `audit_logs`).
- `backend/ai_analyzer.py`: Hybrid deterministic + optional OpenAI/Anthropic risk analyzer using `prompts/risk_assessment.md`.
- `backend/guardrails.py`: Prompt-injection, policy-evasion, SQLi, and XSS scanner.
- `backend/security.py`: Header-based multi-tenant (`X-Tenant-ID`) and RBAC (`X-User-Role`) permission enforcement, plus optional `X-API-Key`.
- `backend/middleware.py`: Sliding-window rate limiting, request tracing (`X-Request-ID`), latency headers, and security headers.
- `backend/webhooks.py`: SSRF-protected HMAC-SHA256 outbound webhook dispatcher.
- `backend/mcp_server.py`: JSON-RPC 2.0 (`POST /mcp`) and REST (`/mcp/tools`, `/mcp/execute`) MCP server exposing 6 governance tools.
- `frontend/index.html`: XSS-safe dark-mode governance console with Tenant & RBAC switchers, HITL queue, SHA-256 verifier, MCP playground, and L1–L5 readiness view.

## Environment Variables (Replit Secrets)
- `DATABASE_URL` (auto-injected when Replit PostgreSQL is enabled; falls back to SQLite locally)
- `SECRET_KEY` (application secret)
- `API_KEY` (optional; when set, requires `X-API-Key` header)
- `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` + `ENABLE_LIVE_LLM=true` (optional live LLM risk enrichment)
- `RATE_LIMIT_RPM` (default: `120`)
- `STRICT_FOUR_EYES` (`true`/`false`, default: `false`)

## Commands
- Run app: `python3 main.py`
- Run tests: `pytest` (or `make test`)
