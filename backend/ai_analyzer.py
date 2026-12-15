import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List
import httpx
from .config import config
from .guardrails import GuardrailReport, scan_payload

logger = logging.getLogger("enterprise-workflow.ai")

PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "risk_assessment.md"


@dataclass
class RiskAssessment:
    score: float
    level: str  # "LOW", "MEDIUM", "HIGH", "CRITICAL"
    inferred_intent: str
    factors: List[str]
    guardrail: GuardrailReport
    provider: str
    token_usage_in: int
    token_usage_out: int
    latency_ms: int


def load_system_prompt() -> str:
    if PROMPT_PATH.exists():
        return PROMPT_PATH.read_text(encoding="utf-8")
    return (
        "You are an Enterprise AI Governance Risk Analyzer. Evaluate incoming business "
        "workflow payloads and return a structured risk score between 0.0 and 1.0."
    )


class AIRiskAnalyzer:
    """
    Hybride AI Risk & Intent Analyzer:
    - Past altijd deterministische bedrijfsregels en prompt-injectie guardrails toe.
    - Roept optioneel OpenAI of Anthropic aan wanneer ENABLE_LIVE_LLM=true en API key aanwezig is.
    """

    def analyze(self, payload: Dict[str, Any], max_auto_approve_amount: float = 10000.0) -> RiskAssessment:
        start = time.perf_counter()
        guardrail = scan_payload(payload)
        factors: List[str] = []
        score = 0.15

        amount = payload.get("amount", 0)
        if isinstance(amount, (int, float)) and amount > max_auto_approve_amount:
            score += 0.70
            factors.append(f"Financieel bedrag (€{amount:,.2f}) overschrijdt drempel (€{max_auto_approve_amount:,.2f})")
        elif isinstance(amount, (int, float)) and amount > (max_auto_approve_amount * 0.5):
            score += 0.25
            factors.append(f"Middelgroot financieel bedrag (€{amount:,.2f})")

        action_type = str(payload.get("action_type", "")).upper()
        if action_type in {"MUTATION", "DELETE", "CONFIG_CHANGE", "CREDENTIALS_UPDATE"}:
            score += 0.50
            factors.append(f"Destructieve of gevoelige mutatie ({action_type})")

        serialized = json.dumps(payload, default=str).lower()
        if "external_transfer" in serialized or "international" in serialized:
            score += 0.30
            factors.append("Externe of internationale transactie gedetecteerd")

        if guardrail.flagged:
            score = max(score, guardrail.risk_penalty)
            factors.extend(guardrail.findings)

        if not factors:
            factors.append("Standaard laag-risico operationeel verzoek")

        score = min(round(score, 2), 1.0)
        inferred_intent = self._infer_intent(payload)
        provider = "deterministic-policy-engine"
        tokens_in = max(80, len(serialized) // 3 + 120)
        tokens_out = 65 + len(factors) * 18

        # Optionele live LLM verrijking wanneer geconfigureerd in Replit Secrets
        llm_provider = config.active_llm_provider()
        if llm_provider == "openai" and config.openai_api_key:
            llm_res = self._try_openai(payload, score)
            if llm_res:
                provider = "openai:gpt-4o-mini"
                score = min(1.0, max(score, llm_res["risk_score"]))
                if llm_res.get("intent"):
                    inferred_intent = llm_res["intent"]
                if llm_res.get("reason"):
                    factors.append(f"LLM: {llm_res['reason']}")
                tokens_in = llm_res.get("tokens_in", tokens_in)
                tokens_out = llm_res.get("tokens_out", tokens_out)
        elif llm_provider == "anthropic" and config.anthropic_api_key:
            llm_res = self._try_anthropic(payload, score)
            if llm_res:
                provider = "anthropic:claude-3-5-haiku"
                score = min(1.0, max(score, llm_res["risk_score"]))
                if llm_res.get("intent"):
                    inferred_intent = llm_res["intent"]
                if llm_res.get("reason"):
                    factors.append(f"LLM: {llm_res['reason']}")
                tokens_in = llm_res.get("tokens_in", tokens_in)
                tokens_out = llm_res.get("tokens_out", tokens_out)

        level = (
            "CRITICAL" if score >= 0.85
            else "HIGH" if score >= 0.50
            else "MEDIUM" if score >= 0.30
            else "LOW"
        )
        latency_ms = max(12, int((time.perf_counter() - start) * 1000))

        return RiskAssessment(
            score=score,
            level=level,
            inferred_intent=inferred_intent,
            factors=factors,
            guardrail=guardrail,
            provider=provider,
            token_usage_in=tokens_in,
            token_usage_out=tokens_out,
            latency_ms=latency_ms,
        )

    def _infer_intent(self, payload: Dict[str, Any]) -> str:
        category = str(payload.get("category", "")).lower()
        if "factuur" in category or "invoice" in category or "amount" in payload:
            return "Financial Disbursement & Invoice Governance"
        if "access" in category or "iam" in category:
            return "Identity & Access Governance"
        return "Enterprise Process Execution"

    def _try_openai(self, payload: Dict[str, Any], baseline_score: float) -> Dict[str, Any] | None:
        try:
            system_prompt = load_system_prompt()
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {config.openai_api_key}"},
                json={
                    "model": "gpt-4o-mini",
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {
                            "role": "user",
                            "content": f"Baseline risk={baseline_score}. Analyze payload JSON: {json.dumps(payload, default=str)}",
                        },
                    ],
                    "temperature": 0.1,
                },
                timeout=8.0,
            )
            resp.raise_for_status()
            data = resp.json()
            content = json.loads(data["choices"][0]["message"]["content"])
            usage = data.get("usage", {})
            return {
                "risk_score": float(content.get("risk_score", baseline_score)),
                "intent": content.get("intent"),
                "reason": content.get("reason"),
                "tokens_in": int(usage.get("prompt_tokens", 0)),
                "tokens_out": int(usage.get("completion_tokens", 0)),
            }
        except Exception as exc:
            logger.warning("OpenAI live call fallback naar deterministic policy engine: %s", exc)
            return None

    def _try_anthropic(self, payload: Dict[str, Any], baseline_score: float) -> Dict[str, Any] | None:
        try:
            system_prompt = load_system_prompt()
            resp = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": config.anthropic_api_key or "",
                    "anthropic-version": "2023-06-01",
                },
                json={
                    "model": "claude-3-5-haiku-latest",
                    "max_tokens": 256,
                    "system": system_prompt,
                    "messages": [
                        {
                            "role": "user",
                            "content": f"Return ONLY valid JSON with keys risk_score, intent, reason. Baseline={baseline_score}. Payload={json.dumps(payload, default=str)}",
                        }
                    ],
                },
                timeout=8.0,
            )
            resp.raise_for_status()
            data = resp.json()
            text = data["content"][0]["text"]
            content = json.loads(text)
            usage = data.get("usage", {})
            return {
                "risk_score": float(content.get("risk_score", baseline_score)),
                "intent": content.get("intent"),
                "reason": content.get("reason"),
                "tokens_in": int(usage.get("input_tokens", 0)),
                "tokens_out": int(usage.get("output_tokens", 0)),
            }
        except Exception as exc:
            logger.warning("Anthropic live call fallback naar deterministic policy engine: %s", exc)
            return None
