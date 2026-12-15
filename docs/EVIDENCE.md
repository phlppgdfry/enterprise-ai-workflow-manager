# 📋 Bewijs- en Verificatiedossier (Evidence Record — v2.0)

Dit dossier documenteert de concrete, reproduceerbare test- en verificatiebewijzen voor **Enterprise AI Workflow Manager v2.0** ter ondersteuning van **Replit Builder Certification (Level 1 t/m Level 5)** en technische portfolio-audits.

---

## 1. Geautomatiseerde Testsuite Verificatie

- **Datum uitvoering:** 15 december 2026
- **Testframework:** Pytest 9.2.0 op Python 3.14.10
- **Resultaat:** **17 geslaagd, 0 mislukt**

```text
tests/test_api_and_level5.py::test_health_and_security_headers PASSED    [  5%]
tests/test_api_and_level5.py::test_frontend_renders_cleanly PASSED       [ 11%]
tests/test_api_and_level5.py::test_rbac_enforcement_across_roles PASSED  [ 17%]
tests/test_api_and_level5.py::test_audit_verify_and_jsonl_export PASSED  [ 23%]
tests/test_api_and_level5.py::test_mcp_jsonrpc_and_rest_endpoints PASSED [ 29%]
tests/test_api_and_level5.py::test_certification_readiness_level_5 PASSED [ 35%]
tests/test_workflow_engine.py::test_workflow_registration_and_audit PASSED [ 41%]
tests/test_workflow_engine.py::test_high_risk_run_demands_approval PASSED [ 47%]
tests/test_workflow_engine.py::test_low_risk_auto_executes_without_approval PASSED [ 52%]
tests/test_workflow_engine.py::test_approval_flow_completes_workflow PASSED [ 58%]
tests/test_workflow_engine.py::test_rejection_halts_execution_cleanly PASSED [ 64%]
tests/test_workflow_engine.py::test_prompt_injection_guardrail_blocks_auto_execution PASSED [ 70%]
tests/test_workflow_engine.py::test_sha256_hash_chain_detects_tampering PASSED [ 76%]
tests/test_workflow_engine.py::test_multi_tenant_isolation PASSED        [ 82%]
tests/test_workflow_engine.py::test_sqlite_persistence_survives_restart PASSED [ 88%]
tests/test_workflow_engine.py::test_webhook_registration_and_ssrf_guard PASSED [ 94%]
tests/test_workflow_engine.py::test_mcp_platform_extension PASSED        [100%]
```

---

## 2. Geverifieerde Governance- & Level 5 Capabilities

1. **Multi-Tenant Isolatie (Level 5):** Strikte scheiding op `tenant_id` (`default`, `acme-eu` en dynamische tenants); cross-tenant triggers worden geweigerd en eigen financiële drempelwaarden per tenant worden afgedwongen.
2. **Persistente SQLAlchemy 2.0 Datalaag (Level 2):** Automatische schakeling naar Replit PostgreSQL via `DATABASE_URL` met SQLite fallback; data en hash-keten overleven herstarts.
3. **RBAC & Beveiligingsmiddleware (Level 3 & 4):** `VIEWER` en `OPERATOR` worden met `403 Forbidden` geblokkeerd op admin-only endpoints (zoals goedkeuringen), en alle responses bevatten `X-Request-ID`, `X-RateLimit-*` en security headers.
4. **Prompt-Injection Guardrails (Level 4):** Payloads met instruction-override of policy-bypass patronen krijgen automatisch risicoscore `>= 0.90`, forceren `NEEDS_APPROVAL` en schrijven een `SECURITY_ALERT` naar het auditlogboek.
5. **Cryptografisch Geketende SHA-256 Audit Trail (Level 4):** Elke entry ketent vanaf `GENESIS` (`prev_checksum -> checksum`); manipulatie van historische database-records wordt direct gedetecteerd door `/api/audit-logs/verify`.
6. **HMAC-SHA256 Webhooks & SSRF-bescherming (Level 3):** Uitgaande webhooks worden ondertekend met `sha256=...` en blokkeren metadata-IP's zoals `169.254.169.254`.
7. **JSON-RPC 2.0 MCP Server (Level 5):** `POST /mcp` ondersteunt `initialize`, `tools/list`, `tools/call`, `resources/list` en `resources/read` met 6 governance-tools.
8. **Live Readiness Endpoint:** `GET /api/certification/readiness` retourneert `codebase_readiness: "LEVEL_5_READY"` met alle 5 niveaus `VERIFIED`.
