from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.auth import authenticate_caller
from app.data_store import DataStore
from app.models import ToolCallRequest, ToolError, error_response, ok_response
from app.tools.registry import TOOLS, execute_tool


def create_app(store: DataStore | None = None) -> FastAPI:
    app = FastAPI(
        title="Alcovia Secure Agent Tool Service",
        version="1.0.0",
    )
    app.state.store = store if store is not None else DataStore()

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=200,
            content=error_response(
                "invalid_request",
                "Malformed request payload.",
            ),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content=error_response(
                "invalid_request",
                "An unexpected internal error occurred.",
            ),
        )

    @app.get("/")
    def root() -> dict[str, str]:
        return {"status": "ok", "tools": "/tools", "docs": "/docs"}

    @app.get("/tools")
    def list_tools() -> dict[str, object]:
        return {
            "tools": [tool.to_metadata() for tool in TOOLS.values()],
        }

    @app.post("/tools/{tool_name}")
    def call_tool(tool_name: str, payload: ToolCallRequest) -> dict[str, object]:
        data_store: DataStore = app.state.store
        try:
            if tool_name not in TOOLS:
                raise ToolError("not_found", f"Tool '{tool_name}' does not exist.")
            ctx = authenticate_caller(data_store, payload.caller_id, payload.role)
            result = execute_tool(tool_name, ctx, data_store, payload.args)
            return ok_response(result)
        except ToolError as exc:
            return error_response(exc.code, exc.message)

    @app.post("/reset")
    def reset_data() -> dict[str, object]:
        data_store: DataStore = app.state.store
        data_store.reset()
        return ok_response({"reset": True})

    return app


app = create_app()