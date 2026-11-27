
"""
DB lookup tool.

The model can provide report_id only.
tool_call_id is injected by LangChain.
"""

import json
from typing import Annotated

from pydantic import BaseModel, Field
from langchain_core.tools import InjectedToolCallId, StructuredTool


class LookupStatusInput(BaseModel):
    """Arguments exposed to the model."""

    report_id: int = Field(
        gt=0,
        description="조회할 보고서 ID",
    )
    tool_call_id: Annotated[str, InjectedToolCallId]


def make_db_tool(repository, description: str, meter):
    """Create the lookup_status tool."""

    def lookup_status(
        report_id: int,
        tool_call_id: Annotated[str, InjectedToolCallId],
    ) -> str:
        try:
            result = repository.lookup(report_id)

            # Store the original structured result in the execution ledger.
            meter.record_tool_result(tool_call_id, result)

            return json.dumps(
                result,
                ensure_ascii=False,
                default=str,
            )

        except Exception as exc:
            meter.record_tool_error(
                tool_call_id,
                type(exc).__name__,
            )
            raise

    return StructuredTool.from_function(
        func=lookup_status,
        name="lookup_status",
        description=description,
        args_schema=LookupStatusInput,
    )
