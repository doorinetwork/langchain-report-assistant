"""Agent input validation."""

from pydantic import BaseModel, ConfigDict, Field, field_validator

class AgentInput(BaseModel):
    """Validated Agent request."""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=10000)
    report_id: int | None = Field(default=None, gt=0)
    conversation_id: str | None = None

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("question must not be empty.")

        return value

    @field_validator("conversation_id")
    @classmethod
    def validate_conversation_id(
        cls,
        value: str | None,
    ) -> str | None:
        if value is not None:
            value = value.strip()

            if not value:
                raise ValueError(
                    "conversation_id must not be empty."
                )

        return value

def validate_agent_input(data: dict) -> AgentInput:
    """Validate and normalize Agent input."""
    return AgentInput.model_validate(data)
