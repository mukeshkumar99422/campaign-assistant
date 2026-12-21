"""Builds the LangChain v1 agent (create_agent) with the three tools and the audit middleware."""
from typing import Any, Awaitable, Callable

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, ToolCallRequest
from langchain_core.messages import ToolMessage
from langchain_core.tools import StructuredTool
from langgraph.prebuilt import ToolRuntime
from langgraph.types import Command

from app.agent.context import AgentContext
from app.agent.llm import LlmProvider
from app.agent.tools.base import AgentTool
from app.agent.tools.definitions import ALL_TOOLS
from app.agent.tools.executor import ToolExecutor


def build_langchain_tools(executor: ToolExecutor, tools: list[AgentTool]) -> list[StructuredTool]:
    """One StructuredTool per AgentTool. The runtime (brand_id, user_id) is injected and not part of any schema."""
    built = []
    for tool in tools:
        def _make(t: AgentTool) -> StructuredTool:
            def _run(runtime: ToolRuntime[AgentContext], **kwargs: Any) -> str:
                return executor.execute(t, runtime.context, kwargs, runtime.tool_call_id or "")
            return StructuredTool.from_function(
                func=_run, name=t.name, description=t.description, args_schema=t.args_schema
            )
        built.append(_make(tool))
    return built


class ValidationAuditMiddleware(AgentMiddleware):
    """Audits tool calls whose arguments failed validation before the tool ran."""

    def __init__(self, executor: ToolExecutor) -> None:
        super().__init__()
        self._executor = executor

    def _after(self, request: ToolCallRequest, result: Any) -> None:
        if isinstance(result, ToolMessage) and result.status == "error":
            call = request.tool_call
            ctx = request.runtime.context
            self._executor.audit_validation_error(ctx, call["name"], call.get("args") or {}, call["id"])

    def wrap_tool_call(self, request: ToolCallRequest, handler: Callable[[ToolCallRequest], ToolMessage | Command]):
        result = handler(request)
        self._after(request, result)
        return result

    async def awrap_tool_call(self, request: ToolCallRequest, handler: Callable[[ToolCallRequest], Awaitable[ToolMessage | Command]]):
        result = await handler(request)
        self._after(request, result)
        return result


def build_agent(llm: LlmProvider, executor: ToolExecutor, tools: list[AgentTool] | None = None):
    return create_agent(
        llm.chat_model(),
        tools=build_langchain_tools(executor, tools or ALL_TOOLS),
        middleware=[ValidationAuditMiddleware(executor)],
        context_schema=AgentContext,
    )
