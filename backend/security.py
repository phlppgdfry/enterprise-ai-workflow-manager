from dataclasses import dataclass
from typing import Set
from fastapi import Header, HTTPException, Depends
from .config import config
from .models import UserRole


@dataclass
class RequestContext:
    tenant_id: str
    user_id: str
    role: UserRole


ROLE_PERMISSIONS: dict[UserRole, Set[str]] = {
    UserRole.VIEWER: {"read:workflows", "read:runs", "read:metrics", "read:audit"},
    UserRole.AUDITOR: {"read:workflows", "read:runs", "read:metrics", "read:audit", "audit:verify", "audit:export"},
    UserRole.OPERATOR: {
        "read:workflows",
        "read:runs",
        "read:metrics",
        "read:audit",
        "write:workflows",
        "execute:runs",
    },
    UserRole.ADMIN: {
        "read:workflows",
        "read:runs",
        "read:metrics",
        "read:audit",
        "audit:verify",
        "audit:export",
        "write:workflows",
        "execute:runs",
        "approve:runs",
        "manage:webhooks",
        "manage:tenants",
    },
}


def get_request_context(
    x_tenant_id: str = Header(default="default", alias="X-Tenant-ID"),
    x_user_id: str = Header(default="phlppgdfry", alias="X-User-ID"),
    x_user_role: str = Header(default="ADMIN", alias="X-User-Role"),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> RequestContext:
    if config.api_key and x_api_key != config.api_key:
        raise HTTPException(status_code=401, detail="Ongeldige of ontbrekende X-API-Key.")

    try:
        role = UserRole(x_user_role.upper())
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Ongeldige rol '{x_user_role}'. Gebruik een van: {[r.value for r in UserRole]}",
        )

    tenant_slug = x_tenant_id.strip().lower() or "default"
    return RequestContext(tenant_id=tenant_slug, user_id=x_user_id.strip() or "anonymous", role=role)


def require_permission(permission: str):
    def _checker(ctx: RequestContext = Depends(get_request_context)) -> RequestContext:
        allowed = ROLE_PERMISSIONS.get(ctx.role, set())
        if permission not in allowed:
            raise HTTPException(
                status_code=403,
                detail=f"Rol '{ctx.role.value}' mist vereiste permissie '{permission}'.",
            )
        return ctx

    return _checker
