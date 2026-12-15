# Replit Agent Playbook — Level 5 Master Builder Playbook

Gebruik deze gerichte prompts in **Replit Agent** (binnen je actieve Replit Core/Pro workspace) om je project live te koppelen aan Replit PostgreSQL, Secrets en Production Deployments — exact de platformsignalen die Replit's automatische Builder Certification meet.

## Prompt 1 — PostgreSQL & Secrets Koppeling (Level 2 & 3 signaal)
> Provision a Replit PostgreSQL database for this project so `DATABASE_URL` is automatically injected. Verify `/health` reports `"database_backend": "postgresql"` and `"database_connected": true`. Run `pytest` and confirm all tests pass.

## Prompt 2 — Production Deployment & Health Check (Level 4 signaal)
> Configure and publish an Autoscale / CloudRun deployment using `.replit` on port 5000. Verify `/health`, `/api/certification/readiness`, and the interactive UI at `/` load cleanly without errors.

## Prompt 3 — Live MCP & Multi-Tenant Validatie (Level 5 signaal)
> Test the JSON-RPC 2.0 MCP endpoint at `POST /mcp` (`initialize`, `tools/list`, `tools/call` for `verify_audit_integrity`) across both tenants (`default` and `acme-eu`), and publish this workspace as a reusable public Replit Template using `template.json`.
