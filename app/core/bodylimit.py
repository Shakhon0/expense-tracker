"""A ceiling on request size.

Without it one anonymous request with a huge body is read into memory whole, and a small server
(512 MB) dies. The declared length is checked first; a body sent without one is counted as it arrives."""

from fastapi import HTTPException
from starlette.responses import JSONResponse

MAX_BODY = 256 * 1024  # any JSON this app takes is far smaller
MAX_IMPORT_BODY = 3 * 1024 * 1024  # CSV import: the route itself allows 2 MB and explains it nicely


class BodyLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = MAX_IMPORT_BODY if scope["path"].startswith("/import/") else MAX_BODY
        declared = dict(scope["headers"]).get(b"content-length", b"0")
        if not declared.isdigit() or int(declared) > limit:
            return await JSONResponse({"detail": "Request is too large"}, 413)(scope, receive, send)
        seen = 0

        async def counted():
            nonlocal seen
            message = await receive()
            seen += len(message.get("body") or b"")
            if seen > limit:
                raise HTTPException(413, "Request is too large")
            return message

        await self.app(scope, counted, send)
