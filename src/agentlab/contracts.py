"""Provider-independent actions, usage, and run settings."""

from dataclasses import dataclass, field
from typing import Annotated, Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

ProviderName = Literal["mock", "openai-compatible", "local"]
StrategyName = Literal["direct", "tool-calling", "plan-execute"]
ToolName = Literal["calculator", "text_search", "document_lookup", "json_query", "text_statistics"]
UNAVAILABLE = "unavailable"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class RunConfig(StrictModel):
    strategy: StrategyName = "tool-calling"
    max_steps: int = Field(12, ge=1, le=100)
    timeout: float = Field(30.0, gt=0, le=600)
    max_tool_calls: int = Field(8, ge=0, le=100)
    max_tokens: int | None = Field(None, ge=1, le=10_000_000)
    enabled_tools: list[ToolName] | None = Field(None, max_length=5)
    max_action_retries: int = Field(1, ge=0, le=3)


class Final(StrictModel):
    kind: Literal["final"]
    answer: str = Field(min_length=1, max_length=16_000)


class ToolCall(StrictModel):
    kind: Literal["tool"]
    name: str = Field(min_length=1, max_length=64)
    arguments: dict[str, Any] = Field(max_length=20)


class Plan(StrictModel):
    kind: Literal["plan"]
    steps: list[Annotated[str, Field(min_length=1, max_length=500)]] = Field(
        min_length=1, max_length=8
    )


class StepDone(StrictModel):
    kind: Literal["step_done"]
    summary: str = Field(min_length=1, max_length=2000)


class Fail(StrictModel):
    kind: Literal["fail"]
    reason: str = Field(min_length=1, max_length=1000)


Action = Final | ToolCall | Plan | StepDone | Fail
ACTION = TypeAdapter(Annotated[Action, Field(discriminator="kind")])


class Usage(StrictModel):
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)


@dataclass(frozen=True)
class ModelRequest:
    task: str
    phase: str
    tools: list[dict]
    history: list[dict]
    plan: list[str]
    step: int
    remaining_tokens: int | None
    correction: str | None = None


@dataclass(frozen=True)
class ModelReply:
    content: str | dict
    usage: Usage | None = None
    model: str | None = None
    fingerprint: str | None = None
    finish_reason: str | None = None


class Provider(Protocol):
    metadata: dict
    secrets: tuple[str, ...]
    timeout: float

    async def respond(self, request: ModelRequest) -> ModelReply: ...


class LabError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass
class Run:
    id: str
    task: str
    config: dict
    started_at: str
    status: str = "running"
    events: list[dict] = field(default_factory=list)
    elapsed_ms: float | None = None
    output: str | None = None
    error: dict | None = None
    steps: int = 0
    tool_calls: int = 0
    token_usage: dict | str = UNAVAILABLE
    cost_usd: float | str = UNAVAILABLE
    retries: int = 0
    retry_token_usage: dict | str = UNAVAILABLE
    retry_cost_usd: float | str = UNAVAILABLE
