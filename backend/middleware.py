import time
import uuid
from collections import defaultdict, deque
from typing import Deque, Dict
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from .config import config


class RateLimitAndSecurityMiddleware(BaseHTTPMiddleware):
    """Sliding-window rate limiting, request tracing en beveiligingsheaders."""

    def __init__(self, app, rpm: int | None = None):
        super().__init__(app)
        self.rpm = rpm or config.rate_limit_rpm
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next) -> Response:
        start = time.perf_counter()
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())

        # Health endpoint altijd toestaan zonder rate limit
        if request.url.path != "/health" and self.rpm > 0:
            client_ip = request.client.host if request.client else "local"
            tenant = request.headers.get("X-Tenant-ID", "default")
            bucket_key = f"{client_ip}:{tenant}"
            now = time.time()
            window_start = now - 60.0
            q = self._hits[bucket_key]
            while q and q[0] < window_start:
                q.popleft()

            if len(q) >= self.rpm:
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": "Rate limit overschreden. Probeer over enkele seconden opnieuw.",
                        "request_id": request_id,
                    },
                    headers={
                        "X-Request-ID": request_id,
                        "X-RateLimit-Limit": str(self.rpm),
                        "X-RateLimit-Remaining": "0",
                        "Retry-After": "60",
                    },
                )
            q.append(now)
            remaining = max(0, self.rpm - len(q))
        else:
            remaining = self.rpm

        response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-Ms"] = str(elapsed_ms)
        response.headers["X-RateLimit-Limit"] = str(self.rpm)
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response
