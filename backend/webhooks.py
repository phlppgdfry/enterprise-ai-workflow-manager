import hashlib
import hmac
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List
from urllib.parse import urlparse
import httpx
from .database import DatabaseManager, WebhookRow

logger = logging.getLogger("enterprise-workflow.webhooks")

BLOCKED_HOSTS = {"169.254.169.254", "metadata.google.internal", "0.0.0.0"}


def validate_webhook_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Webhook URL moet beginnen met http:// of https:// en een geldige host bevatten.")
    host = (parsed.hostname or "").lower()
    if host in BLOCKED_HOSTS:
        raise ValueError(f"Webhook host '{host}' is geblokkeerd door SSRF-beveiliging.")
    return url.strip()


def sign_payload(secret: str, body: bytes) -> str:
    digest = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


class WebhookDispatcher:
    """Verzendt HMAC-SHA256 ondertekende webhook-notificaties per tenant."""

    def __init__(self, db: DatabaseManager):
        self.db = db

    def dispatch(self, tenant_id: str, event: str, payload: Dict[str, Any], dry_run: bool = False) -> List[Dict[str, Any]]:
        deliveries: List[Dict[str, Any]] = []
        envelope = {
            "event": event,
            "tenant_id": tenant_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": payload,
        }
        body = json.dumps(envelope, default=str, sort_keys=True).encode("utf-8")

        with self.db.session() as session:
            hooks = (
                session.query(WebhookRow)
                .filter(WebhookRow.tenant_id == tenant_id, WebhookRow.is_active.is_(True))
                .all()
            )
            for hook in hooks:
                events = json.loads(hook.events_json or "[]")
                if event not in events and "*" not in events:
                    continue

                signature = sign_payload(hook.secret, body)
                status_code = 200
                error_msg = None

                if not dry_run:
                    try:
                        resp = httpx.post(
                            hook.url,
                            content=body,
                            headers={
                                "Content-Type": "application/json",
                                "X-Workflow-Event": event,
                                "X-Workflow-Signature": signature,
                                "X-Tenant-ID": tenant_id,
                            },
                            timeout=3.0,
                        )
                        status_code = resp.status_code
                    except Exception as exc:
                        status_code = 0
                        error_msg = str(exc)
                        logger.warning("Webhook delivery failed (%s -> %s): %s", event, hook.url, exc)

                hook.last_status_code = status_code
                hook.last_delivered_at = datetime.now(timezone.utc)
                deliveries.append(
                    {
                        "webhook_id": hook.id,
                        "name": hook.name,
                        "url": hook.url,
                        "event": event,
                        "signature": signature,
                        "status_code": status_code,
                        "dry_run": dry_run,
                        "error": error_msg,
                    }
                )
            session.commit()

        return deliveries
