
"""Agent service using LangChain tool calling without LangGraph."""

import asyncio
import json
import re
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI

from app.services.validator import validate_agent_input


SYSTEM_PROMPT = """당신은 보고서 정보를 조회하고 설명하는 AI Agent입니다.

다음 규칙을 반드시 준수하세요.

1. 보고서의 인덱싱 상태, revision, 벡터 등록 여부 등을 질문받으면
   반드시 lookup_status 도구를 호출하여 확인하세요.
2. 도구에서 반환한 데이터만 근거로 답변하세요.
3. 확인되지 않은 보고서 정보나 revision을 추측하지 마세요.
4. 도구 실행 결과를 사용자가 이해하기 쉬운 한국어로 설명하세요.
5. 도구 실행 결과가 not_found이면 보고서를 찾을 수 없다고 답변하세요.
6. SQL을 직접 작성하거나 실행하지 마세요.
7. 조회 결과에 없는 정보를 임의로 만들어 내지 마세요.
"""


class AgentService:
    """LLM Agent with manually managed tool-calling iterations."""

    def __init__(self, settings, tools, retriever, meter):
        self.settings = settings
        self.tools = list(tools)
        self.retriever = retriever
        self.meter = meter
        self.tools_by_name = {tool.name: tool for tool in self.tools}
        self.llm = self._create_llm()

        self.max_tool_calls = int(getattr(settings, "MAX_TOOL_CALLS", 4))
        self.max_model_calls = int(getattr(settings, "MAX_MODEL_CALLS", 14))
        self.timeout = float(
            getattr(settings, "AGENT_TIMEOUT",
                    getattr(settings, "LLM_TIMEOUT_SECONDS", 120))
        )

        if self.max_tool_calls < 1:
            raise ValueError("MAX_TOOL_CALLS must be positive.")
        if self.max_model_calls < 1:
            raise ValueError("MAX_MODEL_CALLS must be positive.")
        if self.timeout <= 0:
            raise ValueError("AGENT_TIMEOUT must be positive.")

    @staticmethod
    def _get_secret_value(value):
        """Extract a plain string from Pydantic SecretStr."""
        if value is None:
            return None
        if hasattr(value, "get_secret_value"):
            return value.get_secret_value()
        return str(value)

    def _create_llm(self):
        """Initialize the OpenAI chat model."""
        provider = getattr(self.settings, "LLM_PROVIDER", "openai")
        if provider != "openai":
            raise ValueError(f"Unsupported LLM provider: {provider}")

        api_key = getattr(self.settings, "OPENAI_API_KEY", None)
        if api_key is None:
            api_key = getattr(self.settings, "LLM_API_KEY", None)

        api_key = self._get_secret_value(api_key)
        if not api_key or not api_key.strip():
            raise ValueError("OpenAI API key is not configured.")

        model_name = getattr(self.settings, "LLM_MODEL", None)
        if not model_name:
            raise ValueError("LLM_MODEL is not configured.")

        timeout = getattr(
            self.settings, "LLM_TIMEOUT_SECONDS",
            getattr(self.settings, "LLM_TIMEOUT", 60)
        )
        max_retries = getattr(self.settings, "LLM_MAX_RETRIES", 2)
        base_url = getattr(self.settings, "LLM_BASE_URL", None)

        kwargs = {
            "model": model_name,
            "api_key": api_key,
            "timeout": timeout,
            "max_retries": max_retries,
        }

        if base_url:
            kwargs["base_url"] = base_url

        # 일부 OpenAI reasoning 모델은 temperature 파라미터를 지원하지 않는다.
        return ChatOpenAI(**kwargs)

    @staticmethod
    def _requires_status_lookup(question: str) -> bool:
        """Identify report lookup requests in Korean and English."""
        normalized = question.casefold()

        status_keywords = (
            "상태", "현황", "처리", "등록", "조회", "확인",
            "인덱스", "인덱싱", "임베딩", "임베드", "벡터", "보고서",
            "revision", "embedding", "embed", "index",
            "indexed", "indexing", "status", "report", "lookup",
        )

        has_report_id = re.search(r"\b\d+\b", question) is not None
        has_status_intent = any(
            keyword in normalized for keyword in status_keywords
        )
        return has_report_id and has_status_intent

    @staticmethod
    def _extract_content(content: Any) -> str:
        """Convert LangChain message content into plain text."""
        if isinstance(content, str):
            return content

        if isinstance(content, list):
            parts = []
            for item in content:
                if isinstance(item, dict):
                    if item.get("type") == "text":
                        parts.append(item.get("text", ""))
                else:
                    parts.append(str(item))
            return "\n".join(parts)

        return str(content) if content is not None else ""

    @staticmethod
    def _extract_tool_status(content: Any) -> str:
        """Extract the actual status returned by a tool."""
        text = AgentService._extract_content(content).strip()

        try:
            result = json.loads(text)
        except (TypeError, ValueError):
            return "completed"

        if isinstance(result, dict):
            status = result.get("status")
            if isinstance(status, str) and status:
                return status

        return "completed"

    @staticmethod
    def _validate_citations(answer: str, evidence: list[Any]) -> bool:
        """Validate numeric citation indexes against the evidence list.

        Supported citation format:
            [1], [2], [3], ...

        Answers without citation markers pass this check because
        there are no citation references to compare.
        """
        citation_indexes = {
            int(value) for value in re.findall(r"\[(\d+)\]", answer)
        }

        if not citation_indexes:
            return True

        if not isinstance(evidence, list) or not evidence:
            return False

        return all(1 <= index <= len(evidence) for index in citation_indexes)

    @staticmethod
    def _required_tools(question: str) -> set[str]:
        """Return tools required by the current question."""
        if AgentService._requires_status_lookup(question):
            return {"lookup_status"}
        return set()

    @staticmethod
    def _build_validation(
        answer: str,
        evidence: list[Any],
        required_tools: set[str],
        observed_tools: set[str],
    ) -> dict[str, bool]:
        """Build validation results from actual execution data."""
        return {
            "citations_match_context": AgentService._validate_citations(
                answer, evidence
            ),
            "required_tools_observed": required_tools.issubset(
                observed_tools
            ),
        }

    async def _execute_tool(self, tool_call: dict) -> ToolMessage:
        """Execute a requested LangChain tool call."""
        tool_name = tool_call.get("name")
        tool_call_id = tool_call.get("id")

        if not tool_call_id:
            raise RuntimeError("Tool call ID is missing.")

        tool = self.tools_by_name.get(tool_name)
        if tool is None:
            raise RuntimeError(f"Unknown tool requested by LLM: {tool_name}")

        result = await tool.ainvoke(tool_call)

        if isinstance(result, ToolMessage):
            return result

        return ToolMessage(
            content=self._extract_content(result),
            tool_call_id=tool_call_id,
            name=tool_name,
        )

    async def _run(self, question: str) -> dict[str, Any]:
        """Execute the LLM and tool-calling loop."""
        messages = [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=question),
        ]

        tool_trace = []
        detailed_tool_trace = []
        tool_call_count = 0
        model_call_count = 0

        required_tools = self._required_tools(question)
        force_lookup = (
            "lookup_status" in required_tools
            and "lookup_status" in self.tools_by_name
        )

        auto_llm = self.llm.bind_tools(self.tools)
        required_llm = (
            self.llm.bind_tools(self.tools, tool_choice="required")
            if force_lookup
            else auto_llm
        )

        while model_call_count < self.max_model_calls:
            model_call_count += 1

            current_llm = (
                required_llm
                if model_call_count == 1 and force_lookup
                else auto_llm
            )

            response = await current_llm.ainvoke(messages)
            messages.append(response)

            tool_calls = getattr(response, "tool_calls", None) or []

            if not tool_calls:
                answer = self._extract_content(response.content).strip()
                if not answer:
                    raise RuntimeError("LLM returned an empty final answer.")

                evidence = []
                observed_tools = {
                    item["tool"] for item in tool_trace
                }

                validation = self._build_validation(
                    answer=answer,
                    evidence=evidence,
                    required_tools=required_tools,
                    observed_tools=observed_tools,
                )

                return {
                    "status": "completed",
                    "answer": answer,
                    "messages": messages,
                    "evidence": evidence,
                    "validation": validation,
                    "tool_trace": tool_trace,
                    "trace": {
                        "model_calls": model_call_count,
                        "tool_calls": detailed_tool_trace,
                        "tool_call_count": tool_call_count,
                    },
                }

            if tool_call_count + len(tool_calls) > self.max_tool_calls:
                raise RuntimeError("Maximum tool call limit exceeded.")

            for tool_call in tool_calls:
                tool_name = tool_call.get("name")
                tool_call_id = tool_call.get("id")

                tool_message = await self._execute_tool(tool_call)
                messages.append(tool_message)
                tool_call_count += 1

                result_status = self._extract_tool_status(
                    tool_message.content
                )

                # API 테스트에서 사용하는 실제 Tool 실행 결과
                tool_trace.append({
                    "tool": tool_name,
                    "status": result_status,
                })

                # 기존 상세 실행 추적 구조는 유지
                detailed_tool_trace.append({
                    "name": tool_name,
                    "tool_call_id": tool_call_id,
                    "status": "completed",
                })

        raise RuntimeError(
            "Maximum model call limit exceeded before final answer."
        )

    async def ainvoke(self, input_data: dict) -> dict[str, Any]:
        """Validate input and execute the LLM Agent."""
        if not isinstance(input_data, dict):
            raise ValueError("Agent input must be a dictionary.")

        messages = input_data.get("messages", [])
        if not messages:
            raise ValueError("Agent messages must not be empty.")

        last_message = messages[-1]
        if isinstance(last_message, dict):
            question = last_message.get("content", "")
        else:
            question = getattr(last_message, "content", "")

        validated = validate_agent_input({
            "question": question,
            "report_id": input_data.get("report_id"),
            "conversation_id": input_data.get("conversation_id"),
        })

        return await asyncio.wait_for(
            self._run(validated.question),
            timeout=self.timeout,
        )
