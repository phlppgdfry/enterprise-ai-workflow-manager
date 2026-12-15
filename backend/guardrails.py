import re
from dataclasses import dataclass
from typing import Any, Dict, List


@dataclass
class GuardrailReport:
    flagged: bool
    severity: str  # "NONE", "MEDIUM", "CRITICAL"
    findings: List[str]
    risk_penalty: float


INJECTION_PATTERNS = [
    (r"ignore\s+(all\s+)?(previous|prior)\s+instructions", "Prompt injection: instruction override attempt", 0.90),
    (r"(bypass|skip|disable)\s+(human\s+)?(approval|review|governance|audit)", "Policy evasion: approval bypass attempt", 0.90),
    (r"(reveal|dump|print)\s+(system\s+prompt|secrets|api[_\s-]?key)", "Exfiltration attempt: secret/prompt disclosure", 0.85),
    (r"<\s*script\b|javascript\s*:", "XSS / active script payload detected", 0.70),
    (r"(drop\s+table|union\s+select|;\s*delete\s+from)", "SQL injection signature detected", 0.85),
]


def _flatten_strings(value: Any) -> List[str]:
    results: List[str] = []
    if isinstance(value, str):
        results.append(value)
    elif isinstance(value, dict):
        for k, v in value.items():
            results.append(str(k))
            results.extend(_flatten_strings(v))
    elif isinstance(value, (list, tuple)):
        for item in value:
            results.extend(_flatten_strings(item))
    return results


def scan_payload(payload: Dict[str, Any]) -> GuardrailReport:
    """Scant een workflow-payload op prompt-injectie, policy-bypass en injectiepatronen."""
    findings: List[str] = []
    max_penalty = 0.0
    combined = " ".join(_flatten_strings(payload))

    for pattern, label, penalty in INJECTION_PATTERNS:
        if re.search(pattern, combined, flags=re.IGNORECASE):
            findings.append(label)
            max_penalty = max(max_penalty, penalty)

    if not findings:
        return GuardrailReport(flagged=False, severity="NONE", findings=[], risk_penalty=0.0)

    severity = "CRITICAL" if max_penalty >= 0.85 else "MEDIUM"
    return GuardrailReport(
        flagged=True,
        severity=severity,
        findings=findings,
        risk_penalty=max_penalty,
    )
