"""Baseline security headers on every response (API, SSE and static files).

Pure ASGI on purpose: BaseHTTPMiddleware buffers/wraps the body iterator and would break SSE
streaming. Only the response start message is touched; body chunks pass straight through.

The Content-Security-Policy is passed in: it carries a hash of the built page's inline theme
script (see app.api.static). Cache-Control is left to the routes.
"""
HEADERS = (
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
    (b"x-frame-options", b"DENY"),
)


class SecurityHeadersMiddleware:
    def __init__(self, app, csp: str | None = None):
        self.app = app
        self.headers = (*HEADERS, *([(b"content-security-policy", csp.encode())] if csp else []))

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                present = {k.lower() for k, _ in message.get("headers", [])}
                extra = [h for h in self.headers if h[0] not in present]
                message = {**message, "headers": [*message.get("headers", []), *extra]}
            await send(message)

        await self.app(scope, receive, send_with_headers)
