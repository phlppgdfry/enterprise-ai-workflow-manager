# Enterprise AI Workflow Manager (v2.0)

[![CI](https://github.com/phlppgdfry/enterprise-ai-workflow-manager/actions/workflows/ci.yml/badge.svg)](.github/workflows/ci.yml)
[![Replit Ready](https://img.shields.io/badge/Replit-CloudRun%20%2B%20PostgreSQL-blue)](.replit)
[![MCP 2.0](https://img.shields.io/badge/MCP-JSON--RPC%202.0-8B5CF6)](backend/mcp_server.py)
[![Governance](https://img.shields.io/badge/Governance-Multi--Tenant%20HITL%20%2B%20SHA--256-orange)](docs/ARCHITECTURE.md)

Een multi-tenant, productieklare webapplicatie en AI-governance workflow-engine die bedrijfsverzoeken vertaalt naar veilige, geautomatiseerde werkstromen met **Human-in-the-Loop (HITL)** fiattering, **RBAC**, **prompt-injectie guardrails**, **cryptografisch geketende SHA-256 audit logs**, **HMAC-SHA256 webhooks** en een **JSON-RPC 2.0 Model Context Protocol (MCP) server**.

Ontworpen als complete referentie-architectuur voor **Replit Builder Certification (Level 1 t/m Level 5 — Master Builder)** en **LinkedIn Connected Apps**.

---

## 🏛️ Kernfunctionaliteit

- **Multi-Tenant Isolatie (Level 5):** Strikte scheiding per organisatie via `X-Tenant-ID` (standaard `default` en `acme-eu` geconfigureerd, plus API om nieuwe tenants aan te maken).
- **Persistente SQLAlchemy 2.0 Datalaag (Level 2):** Gebruikt automatisch **Replit PostgreSQL** zodra `DATABASE_URL` aanwezig is, met naadloze SQLite-fallback lokaal.
- **RBAC & Beveiligingsmiddleware (Level 3 & 4):** Afgedwongen rollen (`ADMIN`, `OPERATOR`, `AUDITOR`, `VIEWER`), optionele `X-API-Key`, Four-Eyes beleid, sliding-window rate limiting en security headers.
- **Hybride AI Risk Analyzer & Guardrails (Level 2 & 4):** Gestructureerde prompts in [`prompts/risk_assessment.md`](prompts/risk_assessment.md), deterministische risicoregels, prompt-injectie detectie én optionele live OpenAI/Anthropic-verrijking via Replit Secrets.
- **Tamper-Evident SHA-256 Hash-Chain (Level 4):** Elke audit-entry ketent cryptografisch aan de voorgaande checksum, met live verificatie (`/api/audit-logs/verify`) en JSONL-export (`/api/audit-logs/export`).
- **HMAC-SHA256 Webhooks (Level 3):** SSRF-beveiligde uitgaande event-notificaties met cryptografische handtekening.
- **JSON-RPC 2.0 MCP Server (Level 5):** Standaard `POST /mcp` (`initialize`, `tools/list`, `tools/call`, `resources/list`, `resources/read`) plus REST endpoints (`/mcp/tools`, `/mcp/execute`) met 6 governance-tools.
- **Interactieve Governance Console:** Live Tenant/RBAC switcher, quick-test presets (inclusief prompt-injectie simulatie), audit chain verifier, MCP Playground en Replit L1–L5 Readiness overzicht.

---

## 🚀 Snelle Start

```bash
# Installeer dependencies
make install

# Draai de volledige geautomatiseerde testsuite
make test

# Start de applicatie op http://localhost:5000
make run
```

- **Interactieve UI:** `http://localhost:5000/`
- **OpenAPI / Swagger:** `http://localhost:5000/docs`
- **Health Check:** `http://localhost:5000/health`
- **Replit L1–L5 Readiness:** `http://localhost:5000/api/certification/readiness`

---

## 🎓 Replit Certification & LinkedIn

Zie [`CERTIFICATION_ROADMAP.md`](CERTIFICATION_ROADMAP.md) voor het volledige stappenplan om op Replit **Level 5 — Master Builder** te behalen en je geverifieerde badge aan LinkedIn te koppelen, [`prompts/replit_agent_playbook.md`](prompts/replit_agent_playbook.md) voor kant-en-klare Replit Agent prompts, en [`docs/EVIDENCE.md`](docs/EVIDENCE.md) voor het actuele verificatiedossier.

---

## 📄 Licentie
MIT License — Philippe Godfroy
