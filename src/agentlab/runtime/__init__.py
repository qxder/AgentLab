"""Bounded, provider-independent action loop."""

import asyncio
import json
from collections import Counter
from datetime import UTC, datetime
from time import perf_counter
from uuid import uuid4

from pydantic import ValidationError

from agentlab.contracts import (
    ACTION, UNAVAILABLE, Fail, Final, LabError, ModelRequest, Plan, Provider, Run,
    RunConfig, StepDone, ToolCall,
)
from agentlab.strategies import Strategy
from agentlab.tools import Registry
from agentlab.tracing import Redactor


class Runtime:
    def __init__(self, provider: Provider, registry: Registry):
        self.provider = provider
        self.registry = registry
        self.redactor = Redactor(provider.secrets)

    def prepare(self, task: str, config: RunConfig) -> Run:
        if not task.strip() or len(task) > 16_000:
            raise LabError("invalid_task", "Task must contain 1 to 16000 characters")
        try:
            task.encode("utf-8")
        except UnicodeError as exc:
            raise LabError("invalid_task", "Task contains invalid Unicode") from exc
        return Run(str(uuid4()), self.redactor.clean(task), self.redactor.clean({
            **config.model_dump(), "model_settings": self.provider.metadata,
        }), datetime.now(UTC).isoformat())

    async def run(self, task: str, config: RunConfig, *, record: Run | None = None) -> Run:
        run = record if record is not None else self.prepare(task, config)
        execution = _Execution(self, task, config, run)
        started = perf_counter()
        try:
            async with asyncio.timeout(config.timeout):
                run.output = self.redactor.clean(await execution.loop())
            run.status = "succeeded"
        except TimeoutError:
            run.status = "timed_out"
            run.error = {"code": "timeout", "message": "Run or model deadline exceeded"}
        except asyncio.CancelledError:
            run.status = "cancelled"
            run.error = {"code": "cancelled", "message": "Execution was cancelled"}
        except LabError as exc:
            run.status = "failed"
            run.error = self.redactor.clean({"code": exc.code, "message": str(exc)})
        except Exception:
            run.status = "failed"
            run.error = {"code": "internal_error", "message": "Unexpected runtime failure"}
        finally:
            run.elapsed_ms = (perf_counter() - started) * 1000
            execution.finish_usage()
        return run


class _Execution:
    def __init__(self, runtime: Runtime, task: str, config: RunConfig, run: Run):
        self.runtime = runtime
        self.task = task
        self.config = config
        self.run = run
        self.strategy = Strategy(config.strategy)
        self.registry = runtime.registry.restrict(config.enabled_tools)
        self.history: list[dict] = []
        self.calls: Counter[str] = Counter()
        self.usage: Counter[str] = Counter()
        self.usage_reports = 0

    def event(self, kind: str, started: float, **fields) -> None:
        event = {"sequence": len(self.run.events) + 1, "type": kind,
                 "model_step": self.run.steps, "phase": self.strategy.phase,
                 "plan_step": self.strategy.step if self.strategy.phase == "execute" else None,
                 "duration_ms": (perf_counter() - started) * 1000, **fields}
        self.run.events.append(self.runtime.redactor.clean(event))

    async def loop(self) -> str:
        while self.run.steps < self.config.max_steps:
            # A provider may return without yielding (as the deterministic mock does).
            await asyncio.sleep(0)
            remaining = self.config.max_tokens
            if remaining is not None:
                remaining -= self.usage["total_tokens"]
                if remaining <= 0:
                    raise LabError("token_budget_exceeded", "Token budget exhausted")
            self.run.steps += 1
            action = await self.model_action(remaining)
            if isinstance(action, Final):
                return action.answer
            if isinstance(action, Fail):
                if self.history and self.history[-1]["type"] == "observation":
                    result = self.history[-1]["result"]
                    if not result["ok"]:
                        raise LabError(result["code"], result["message"])
                raise LabError("model_reported_failure", action.reason)
            if isinstance(action, ToolCall):
                await self.tool_action(action)
            elif isinstance(action, (Plan, StepDone)):
                self.history.append({"type": "action", "action": action.model_dump()})
        raise LabError("step_limit_exceeded", "Maximum model steps reached")

    async def model_action(self, remaining: int | None):
        strategy = self.strategy
        request = ModelRequest(
            self.task, strategy.phase, self.registry.schemas() if strategy.uses_tools else [],
            self.history.copy(), strategy.plan.copy(), strategy.step, remaining,
        )
        started = perf_counter()
        event = {}
        try:
            async with asyncio.timeout(self.runtime.provider.timeout):
                reply = await self.runtime.provider.respond(request)
            event.update(model=reply.model, fingerprint=reply.fingerprint,
                         usage=reply.usage.model_dump() if reply.usage else UNAVAILABLE)
            if reply.usage:
                self.usage_reports += 1
                self.usage.update(reply.usage.model_dump())
            try:
                action = (ACTION.validate_json(reply.content) if isinstance(reply.content, str)
                          else ACTION.validate_python(reply.content))
                json.dumps(action.model_dump(), ensure_ascii=False, allow_nan=False).encode("utf-8")
            except (ValidationError, ValueError, TypeError, UnicodeError) as exc:
                raise LabError("invalid_model_output", "Model did not return a valid JSON action") from exc
            event["output"] = action.model_dump()
            if remaining is not None:
                if reply.usage is None:
                    raise LabError("token_usage_unavailable", "Cannot enforce the configured token budget")
                if reply.usage.total_tokens > remaining:
                    raise LabError("token_budget_exceeded", "Model response exceeded the token budget")
            # Record the action under the phase that requested it, before advancing.
            strategy.accept(action)
            event["next_phase"] = strategy.phase
            return action
        except TimeoutError:
            event["error"] = "timeout"
            raise
        except asyncio.CancelledError:
            event["error"] = "interrupted"
            raise
        except LabError as exc:
            event["error"] = exc.code
            raise
        except Exception:
            event["error"] = "internal_error"
            raise
        finally:
            self.event("model", started, phase=request.phase,
                       plan_step=request.step if request.phase == "execute" else None, **event)

    async def tool_action(self, action: ToolCall) -> None:
        started = perf_counter()
        event = {"name": action.name, "arguments": action.arguments}
        try:
            if self.run.tool_calls >= self.config.max_tool_calls:
                raise LabError("tool_budget_exceeded", "Tool call budget exhausted")
            signature = json.dumps(action.model_dump(), sort_keys=True, ensure_ascii=False)
            self.calls[signature] += 1
            if self.calls[signature] > 2:
                raise LabError("repeated_tool_call", "The same tool arguments were attempted more than twice")
            self.run.tool_calls += 1
            result = await self.registry.execute(action)
            event["result"] = result
            self.history.append({"type": "observation", "step": self.strategy.step,
                                 "call": action.model_dump(), "result": result})
        except LabError as exc:
            event["error"] = exc.code
            raise
        except asyncio.CancelledError:
            event["error"] = "interrupted"
            raise
        finally:
            self.event("tool", started, **event)

    def finish_usage(self) -> None:
        if not self.run.steps or self.usage_reports != self.run.steps:
            return
        self.run.token_usage = dict(self.usage)
        settings = self.runtime.provider.metadata
        input_rate = settings.get("input_per_million")
        output_rate = settings.get("output_per_million")
        if input_rate is not None and output_rate is not None:
            self.run.cost_usd = (
                self.usage["input_tokens"] * input_rate + self.usage["output_tokens"] * output_rate
            ) / 1_000_000
