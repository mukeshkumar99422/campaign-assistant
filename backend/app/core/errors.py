from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

# Fixed chat reply texts for guardrail errors (section 8).
CHAT_TEXT = {
    "SENSITIVE_DATA_BLOCKED": "I can’t share that. I can help with participant names, attendance, reviews and your campaigns.",
    "ACTION_NOT_ALLOWED": "I can’t do that. I can create campaign drafts, and you approve or reject them in the app.",
    "NOT_FOUND": "Not found",
    "CONFLICT": "The campaign changed or was already processed",
    "UNAUTHENTICATED": "Please log in",
    "LLM_UNAVAILABLE": "The assistant is unavailable, try again",
    "STEP_LIMIT": "I couldn’t finish that, please rephrase",
}


class AppError(Exception):
    """An API-level error with an HTTP status and a stable code."""

    def __init__(self, code: str, message: str, status_code: int) -> None:
        super().__init__(message)
        self.code, self.message, self.status_code = code, message, status_code


def not_found() -> AppError:
    return AppError("NOT_FOUND", "Not found", 404)


def conflict() -> AppError:
    return AppError("CONFLICT", CHAT_TEXT["CONFLICT"], 409)


def unauthenticated() -> AppError:
    return AppError("UNAUTHENTICATED", CHAT_TEXT["UNAUTHENTICATED"], 401)


def validation_error(message: str) -> AppError:
    return AppError("VALIDATION_ERROR", message, 422)


class GuardrailViolation(Exception):
    """Raised by the policy engine / input guardrail. The agent layer turns it into a fixed reply."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(detail or code)
        self.code, self.detail = code, detail

    @property
    def reply(self) -> str:
        return CHAT_TEXT[self.code]


def install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse({"error": {"code": exc.code, "message": exc.message}}, status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        parts = []
        for e in exc.errors():
            loc = ".".join(str(p) for p in e["loc"] if p != "body")
            parts.append(f"{loc}: {e['msg']}" if loc else e["msg"])
        return JSONResponse(
            {"error": {"code": "VALIDATION_ERROR", "message": "; ".join(parts) or "Invalid input"}}, status_code=422
        )

    @app.exception_handler(GuardrailViolation)
    async def _guardrail(_: Request, exc: GuardrailViolation) -> JSONResponse:
        return JSONResponse({"error": {"code": exc.code, "message": exc.reply}}, status_code=403)
