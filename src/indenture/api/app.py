"""FastAPI application factory, ASGI strict-JSON guard middleware, CORS, and OpenAPI."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from indenture import __version__
from indenture.api.dependencies import (
    MAX_HTTP_BATCH_ITEMS,
    MAX_HTTP_REQUEST_BYTES,
    get_cors_origins,
)
from indenture.api.errors import (
    classify_error_category,
    format_error_response_payload,
    validate_strict_json_object_bytes,
)
from indenture.api.routes import (
    batch,
    capabilities,
    demand,
    fixtures,
    health,
    pricing,
    receipts,
    research,
    validation,
)
from indenture.api.services.batch_service import HttpBatchLimitExceededError
from indenture.domain.errors import ErrorCode, ErrorDetail, IndentureError
from indenture.json_boundary import normalize_json_decimals_for_wire

Scope = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[MutableMapping[str, Any]]]
Send = Callable[[MutableMapping[str, Any]], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]


class StrictJsonGuardMiddleware:
    """ASGI middleware enforcing body byte caps, strict UTF-8, unique keys, and finite JSON."""

    def __init__(self, app: ASGIApp, *, max_bytes: int = MAX_HTTP_REQUEST_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = str(scope.get("method", "GET")).upper()
        path = str(scope.get("path", ""))

        async def send_with_security_headers(message: MutableMapping[str, Any]) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((b"x-content-type-options", b"nosniff"))
                if path.startswith("/api/"):
                    headers.append((b"cache-control", b"no-store"))
                message["headers"] = headers
            await send(message)

        if method not in {"POST", "PUT", "PATCH"} or not path.startswith("/api/"):
            await self.app(scope, receive, send_with_security_headers)
            return

        # Fast-reject declared oversized Content-Length before allocating request body buffers
        for name_bytes, val_bytes in scope.get("headers", ()):
            if name_bytes.lower() == b"content-length":
                try:
                    declared = int(val_bytes.decode("ascii"))
                except ValueError:
                    declared = -1
                if declared > self.max_bytes:
                    err_resp = JSONResponse(
                        status_code=413,
                        content=format_error_response_payload(
                            [
                                ErrorDetail(
                                    code=ErrorCode.INPUT_FILE_ERROR,
                                    field_path="<body_json>",
                                    message=(
                                        f"Request Content-Length exceeds {self.max_bytes} "
                                        "byte limit."
                                    ),
                                    remediation=(
                                        "Reduce payload size or use CLI for large batch manifests."
                                    ),
                                )
                            ],
                            category="INPUT_ERROR",
                        ),
                    )
                    await err_resp(scope, receive, send_with_security_headers)
                    return

        chunks: list[bytes] = []
        total = 0
        more_body = True
        while more_body:
            event = await receive()
            if event["type"] != "http.request":
                break
            chunk = bytes(event.get("body", b""))
            total += len(chunk)
            if total > self.max_bytes:
                err_resp = JSONResponse(
                    status_code=413,
                    content=format_error_response_payload(
                        [
                            ErrorDetail(
                                code=ErrorCode.INPUT_FILE_ERROR,
                                field_path="<body_json>",
                                message=(f"HTTP request body exceeds {self.max_bytes} byte limit."),
                                remediation=(
                                    "Reduce payload size or use CLI for large batch manifests."
                                ),
                            )
                        ],
                        category="INPUT_ERROR",
                    ),
                )
                await err_resp(scope, receive, send_with_security_headers)
                return
            chunks.append(chunk)
            more_body = bool(event.get("more_body", False))

        raw_bytes = b"".join(chunks)
        if not raw_bytes and path == "/api/v1/research/run":
            state = scope.setdefault("state", {})
            state["strict_json_dict"] = None
            wire_bytes: bytes = raw_bytes
        else:
            try:
                parsed_dict = validate_strict_json_object_bytes(raw_bytes, max_bytes=self.max_bytes)
                wire_bytes = json.dumps(
                    normalize_json_decimals_for_wire(parsed_dict),
                    ensure_ascii=True,
                    separators=(",", ":"),
                ).encode("utf-8")
            except ValueError:
                err_resp = JSONResponse(
                    status_code=413,
                    content=format_error_response_payload(
                        [
                            ErrorDetail(
                                code=ErrorCode.INPUT_FILE_ERROR,
                                field_path="<body_json>",
                                message=f"HTTP request body exceeds {self.max_bytes} byte limit.",
                                remediation="Reduce payload size within API limits.",
                            )
                        ],
                        category="INPUT_ERROR",
                    ),
                )
                await err_resp(scope, receive, send_with_security_headers)
                return
            except IndentureError as exc:
                cat = classify_error_category(exc.details)
                err_resp = JSONResponse(
                    status_code=400,
                    content=format_error_response_payload(exc.details, category=cat),
                )
                await err_resp(scope, receive, send_with_security_headers)
                return
            except RecursionError:
                err_resp = JSONResponse(
                    status_code=400,
                    content=format_error_response_payload(
                        [
                            ErrorDetail(
                                code=ErrorCode.INPUT_FILE_ERROR,
                                field_path="<body_json>",
                                message="JSON nesting exceeds safe recursion depth.",
                                remediation="Flatten nested JSON structures before submitting.",
                            )
                        ],
                        category="INPUT_ERROR",
                    ),
                )
                await err_resp(scope, receive, send_with_security_headers)
                return

            state = scope.setdefault("state", {})
            state["strict_json_dict"] = parsed_dict

        replayed = False

        async def replay_receive() -> MutableMapping[str, Any]:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": wire_bytes, "more_body": False}
            return {"type": "http.disconnect"}

        await self.app(scope, replay_receive, send_with_security_headers)


def create_app() -> FastAPI:
    """Create configured FastAPI instance wrapping Indenture's Python financial core."""
    fastapi_app = FastAPI(
        title="Indenture Bond Pricing & Demand Intelligence API",
        version=__version__,
        description=(
            "Thin HTTP adapter exposing Indenture's convention-aware Decimal fixed-income engine, "
            "ARSC numerical stability verification, separated observed/order-book demand "
            "analytics, deterministic SHA-256 receipts, batch valuation, and reproducible research."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    # Register StrictJsonGuardMiddleware first so CORSMiddleware runs outermost
    # and attaches CORS headers even on 400/413 early rejections.
    fastapi_app.add_middleware(StrictJsonGuardMiddleware, max_bytes=MAX_HTTP_REQUEST_BYTES)
    fastapi_app.add_middleware(
        CORSMiddleware,
        allow_origins=get_cors_origins(),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type"],
    )

    @fastapi_app.exception_handler(HttpBatchLimitExceededError)
    async def handle_batch_limit_error(
        _request: Request,
        exc: HttpBatchLimitExceededError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=413,
            content=format_error_response_payload(
                [
                    ErrorDetail(
                        code=ErrorCode.INVALID_INPUT_TYPE,
                        field_path="items",
                        message=(
                            f"Synchronous HTTP batch item count ({exc.item_count}) exceeds limit "
                            f"({MAX_HTTP_BATCH_ITEMS})."
                        ),
                        remediation=(
                            "Split manifest into <= 1000-item HTTP batches or run larger "
                            "manifests via CLI (`indenture batch --mode AUTO`)."
                        ),
                    )
                ],
                category="INPUT_ERROR",
            ),
        )

    @fastapi_app.exception_handler(IndentureError)
    async def handle_indenture_error(_request: Request, exc: IndentureError) -> JSONResponse:
        cat = classify_error_category(exc.details)
        if any(
            d.code == ErrorCode.INPUT_FILE_ERROR and d.field_path == "fixture_id"
            for d in exc.details
        ):
            status_code = 404
        elif cat == "INPUT_ERROR":
            status_code = 400
        else:
            status_code = 422
        return JSONResponse(
            status_code=status_code,
            content=format_error_response_payload(exc.details, category=cat),
        )

    @fastapi_app.exception_handler(RequestValidationError)
    async def handle_fastapi_validation_error(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        details: list[ErrorDetail] = []
        for err in exc.errors():
            loc = ".".join(str(part) for part in err.get("loc", ()) if part != "body") or "<root>"
            err_type = str(err.get("type", "validation_error"))
            msg = str(err.get("msg", "Request validation failed."))
            code = (
                ErrorCode.MISSING_REQUIRED_TERM
                if err_type == "missing"
                else (
                    ErrorCode.UNKNOWN_FIELD_FORBIDDEN
                    if err_type == "extra_forbidden"
                    else ErrorCode.INVALID_INPUT_TYPE
                )
            )
            details.append(
                ErrorDetail(
                    code=code,
                    field_path=loc,
                    message=msg,
                    remediation="Review OpenAPI schema and supply strict valid field types.",
                )
            )
        return JSONResponse(
            status_code=422,
            content=format_error_response_payload(details, category="VALIDATION_ERROR"),
        )

    fastapi_app.include_router(health.router)
    fastapi_app.include_router(capabilities.router)
    fastapi_app.include_router(fixtures.router)
    fastapi_app.include_router(validation.router)
    fastapi_app.include_router(pricing.router)
    fastapi_app.include_router(batch.router)
    fastapi_app.include_router(demand.router)
    fastapi_app.include_router(receipts.router)
    fastapi_app.include_router(research.router)

    return fastapi_app


app = create_app()
