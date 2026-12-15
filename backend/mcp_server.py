import json
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from .security import RequestContext, get_request_context

mcp_router = APIRouter(prefix="/mcp", tags=["Model Context Protocol (JSON-RPC 2.0 & REST)"])


class MCPToolDefinition(BaseModel):
    name: str
    description: str
    inputSchema: Dict[str, Any]


class MCPCallRequest(BaseModel):
    tool_name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)


class JSONRPCRequest(BaseModel):
    jsonrpc: str = "2.0"
    id: Optional[Any] = None
    method: str
    params: Dict[str, Any] = Field(default_factory=dict)


AVAILABLE_TOOLS: List[MCPToolDefinition] = [
    MCPToolDefinition(
        name="list_workflows",
        description="Haalt alle geregistreerde bedrijfsworkflows op voor de actieve tenant.",
        inputSchema={"type": "object", "properties": {}},
    ),
    MCPToolDefinition(
        name="trigger_governed_workflow",
        description="Triggert een geauditeerde bedrijfs-workflow met automatische AI risicoscore, prompt-injectie guardrails en menselijke goedkeuring.",
        inputSchema={
            "type": "object",
            "properties": {
                "workflow_id": {"type": "string", "description": "ID van de doelworkflow"},
                "recipient": {"type": "string", "description": "Leverancier of begunstigde"},
                "amount": {"type": "number", "description": "Financieel bedrag in EUR"},
                "action_type": {"type": "string", "description": "Optioneel actietype (READ, MUTATION, DELETE, CONFIG_CHANGE)"},
                "notes": {"type": "string", "description": "Optionele toelichting of context"},
            },
            "required": ["workflow_id", "recipient", "amount"],
        },
    ),
    MCPToolDefinition(
        name="decide_approval",
        description="Registreert een Human-in-the-Loop goedkeuring of afwijzing voor een openstaande workflow-run.",
        inputSchema={
            "type": "object",
            "properties": {
                "run_id": {"type": "string", "description": "ID van de run die op goedkeuring wacht"},
                "decision": {"type": "string", "enum": ["APPROVED", "REJECTED"]},
                "reason": {"type": "string", "description": "Onderbouwing voor audit trail"},
            },
            "required": ["run_id", "decision"],
        },
    ),
    MCPToolDefinition(
        name="query_audit_trail",
        description="Vraagt onveranderlijke SHA-256 hash-geketende logs op voor compliance-audits.",
        inputSchema={
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "Aantal recente logs (max 50)", "default": 10}
            },
        },
    ),
    MCPToolDefinition(
        name="verify_audit_integrity",
        description="Verifieert cryptografisch de volledige SHA-256 hash-keten van het auditlogboek voor de huidige tenant.",
        inputSchema={"type": "object", "properties": {}},
    ),
    MCPToolDefinition(
        name="get_observability_metrics",
        description="Haalt realtime KPI-, token-, latency- en governance-statistieken op.",
        inputSchema={"type": "object", "properties": {}},
    ),
]


def _dispatch_tool(tool_name: str, arguments: Dict[str, Any], ctx: RequestContext) -> Dict[str, Any]:
    from .api import engine

    if tool_name == "list_workflows":
        workflows = engine.list_workflows(tenant_id=ctx.tenant_id)
        return {"tenant_id": ctx.tenant_id, "workflows": [w.model_dump(mode="json") for w in workflows]}

    if tool_name == "trigger_governed_workflow":
        wf_id = arguments.get("workflow_id")
        if not wf_id:
            raise ValueError("Parameter 'workflow_id' is verplicht.")
        payload = {
            "recipient": arguments.get("recipient", "Onbekend"),
            "amount": arguments.get("amount", 0),
        }
        if arguments.get("action_type"):
            payload["action_type"] = arguments["action_type"]
        if arguments.get("notes"):
            payload["notes"] = arguments["notes"]
        run = engine.trigger_run(wf_id, f"mcp:{ctx.user_id}", payload, tenant_id=ctx.tenant_id)
        return {
            "status": "SUCCESS",
            "run_id": run.id,
            "run_status": run.status.value,
            "risk_score": run.risk_score,
            "risk_factors": run.risk_factors,
        }

    if tool_name == "decide_approval":
        run_id = arguments.get("run_id")
        decision = arguments.get("decision")
        reason = arguments.get("reason")
        if not run_id or not decision:
            raise ValueError("Parameters 'run_id' en 'decision' zijn verplicht.")
        updated = engine.record_decision(
            run_id=run_id,
            reviewer_id=f"mcp:{ctx.user_id}",
            decision=decision,
            reason=reason,
            tenant_id=ctx.tenant_id,
        )
        return {
            "status": "SUCCESS",
            "run_id": updated.id,
            "run_status": updated.status.value,
            "output_result": updated.output_result,
        }

    if tool_name == "query_audit_trail":
        limit = min(max(int(arguments.get("limit", 10)), 1), 50)
        logs = engine.get_audit_logs(tenant_id=ctx.tenant_id, limit=limit)
        return {"tenant_id": ctx.tenant_id, "audit_trail": [entry.model_dump(mode="json") for entry in logs]}

    if tool_name == "verify_audit_integrity":
        result = engine.verify_audit_chain(tenant_id=ctx.tenant_id)
        return result.model_dump(mode="json")

    if tool_name == "get_observability_metrics":
        return engine.get_metrics(tenant_id=ctx.tenant_id)

    raise KeyError(f"Onbekende MCP tool: {tool_name}")


@mcp_router.get("/tools")
def list_mcp_tools():
    """Geeft de geregistreerde Model Context Protocol (MCP) tools terug voor AI Agents."""
    return {
        "protocolVersion": "2025-03-26",
        "serverInfo": {"name": "enterprise-ai-workflow-manager", "version": "2.0.0"},
        "tools": [t.model_dump() for t in AVAILABLE_TOOLS],
    }


@mcp_router.post("/execute")
def execute_mcp_tool(req: MCPCallRequest, ctx: RequestContext = Depends(get_request_context)):
    """Voert een geregistreerde MCP-tool actie uit via REST."""
    try:
        return _dispatch_tool(req.tool_name, req.arguments, ctx)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@mcp_router.post("")
def mcp_jsonrpc_endpoint(req: JSONRPCRequest, ctx: RequestContext = Depends(get_request_context)):
    """Standaard JSON-RPC 2.0 MCP endpoint (initialize, tools/list, tools/call, resources/list, resources/read)."""
    if req.method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req.id,
            "result": {
                "protocolVersion": "2025-03-26",
                "capabilities": {"tools": {}, "resources": {}},
                "serverInfo": {"name": "enterprise-ai-workflow-manager", "version": "2.0.0"},
            },
        }

    if req.method == "tools/list":
        return {
            "jsonrpc": "2.0",
            "id": req.id,
            "result": {"tools": [t.model_dump() for t in AVAILABLE_TOOLS]},
        }

    if req.method == "tools/call":
        name = req.params.get("name", "")
        arguments = req.params.get("arguments") or {}
        try:
            output = _dispatch_tool(name, arguments, ctx)
            return {
                "jsonrpc": "2.0",
                "id": req.id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(output, default=str)}],
                    "structuredContent": output,
                    "isError": False,
                },
            }
        except KeyError as exc:
            return {"jsonrpc": "2.0", "id": req.id, "error": {"code": -32601, "message": str(exc)}}
        except ValueError as exc:
            return {"jsonrpc": "2.0", "id": req.id, "error": {"code": -32602, "message": str(exc)}}

    if req.method == "resources/list":
        return {
            "jsonrpc": "2.0",
            "id": req.id,
            "result": {
                "resources": [
                    {
                        "uri": f"workflow://{ctx.tenant_id}/metrics",
                        "name": "Tenant Observability Metrics",
                        "mimeType": "application/json",
                    },
                    {
                        "uri": f"workflow://{ctx.tenant_id}/audit-verification",
                        "name": "SHA-256 Audit Chain Verification",
                        "mimeType": "application/json",
                    },
                ]
            },
        }

    if req.method == "resources/read":
        uri = req.params.get("uri", "")
        from .api import engine

        if uri.endswith("/metrics"):
            data = engine.get_metrics(tenant_id=ctx.tenant_id)
        elif uri.endswith("/audit-verification"):
            data = engine.verify_audit_chain(tenant_id=ctx.tenant_id).model_dump(mode="json")
        else:
            return {"jsonrpc": "2.0", "id": req.id, "error": {"code": -32602, "message": f"Onbekende resource URI: {uri}"}}
        return {
            "jsonrpc": "2.0",
            "id": req.id,
            "result": {"contents": [{"uri": uri, "mimeType": "application/json", "text": json.dumps(data, default=str)}]},
        }

    return {
        "jsonrpc": "2.0",
        "id": req.id,
        "error": {"code": -32601, "message": f"Onbekende JSON-RPC methode: {req.method}"},
    }
