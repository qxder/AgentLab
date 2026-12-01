"""Deterministic protocol simulator. It reads task text and observations only."""

import json
import operator
import re

from agentlab.contracts import ModelReply, ModelRequest


class MockProvider:
    metadata = {"provider": "mock", "model": "mock-rules-v1", "seed": None,
                "deterministic": True}
    secrets = ()
    timeout = 5.0

    async def respond(self, request: ModelRequest) -> ModelReply:
        return ModelReply(self._action(request), model=self.metadata["model"])

    def _action(self, request: ModelRequest) -> dict:
        if request.phase == "direct":
            return self._direct(request.task)
        calls = _recipe(request.task)
        history = [event for event in request.history if event["type"] == "observation"]
        if request.phase == "plan":
            steps = [f"Use {call['name']} to gather the next result." for call in calls]
            return {"kind": "plan", "steps": steps or ["Interpret the input."]}
        if not calls:
            return _fail("Mock rules could not interpret this task.")
        if request.task.startswith("Repeat calculation "):
            return calls[0]
        if history and not history[-1]["result"]["ok"]:
            return _fail("Mock tool operation failed.")
        if request.phase == "synthesize":
            return _final(history[-1]["result"]["data"])
        if request.phase == "execute" and any(item["step"] == request.step for item in history):
            return {"kind": "step_done", "summary": _answer(history[-1]["result"]["data"])}
        if len(history) == len(calls):
            return _final(history[-1]["result"]["data"])
        call = calls[len(history)]
        if history:
            previous = history[-1]["result"]["data"]
            if call["name"] == "calculator":
                factor = call["arguments"]["expression"]
                call["arguments"]["expression"] = f"({previous['value']}) * ({factor})"
            if call["name"] == "text_statistics":
                call["arguments"]["text"] = previous["text"]
        return call

    def _direct(self, task: str) -> dict:
        match = re.fullmatch(r"Calculate ([0-9]{1,9}) ([+*-]) ([0-9]{1,9})", task)
        if match:
            left, operation, right = match.groups()
            operations = {"+": operator.add, "-": operator.sub, "*": operator.mul}
            return _final({"value": operations[operation](int(left), int(right))})
        return _fail("Mock direct rules could not answer this task.")


def _recipe(task: str) -> list[dict]:
    if match := re.fullmatch(r"(?:Calculate|Repeat calculation) (.+)", task):
        return [_tool("calculator", expression=match[1])]
    if match := re.fullmatch(r"Search for '([^']*)' in '([^']*)'", task, re.DOTALL):
        return [_tool("text_search", query=match[1], text=match[2])]
    if match := re.fullmatch(r"Find '([^']*)' in document (\S+)", task):
        return [_tool("document_lookup", query=match[1], file=match[2])]
    if match := re.fullmatch(r"Query (\S+) at (\S+)(?: and multiply by (.+))?", task):
        steps = [_tool("json_query", file=match[1], path=match[2])]
        if match[3] is not None:
            steps.append(_tool("calculator", expression=match[3]))
        return steps
    if match := re.fullmatch(r"Count words in document (\S+)", task):
        return [_tool("document_lookup", file=match[1]), _tool("text_statistics")]
    if match := re.fullmatch(r"Count words in '([^']*)'", task, re.DOTALL):
        return [_tool("text_statistics", text=match[1])]
    return []


def _tool(name: str, **arguments) -> dict:
    return {"kind": "tool", "name": name, "arguments": arguments}


def _answer(data: dict) -> str:
    if "matches" in data:
        return "\n".join(item["text"] for item in data["matches"]) or "No matches."
    value = data.get("value", data.get("words", data))
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def _final(data: dict) -> dict:
    return {"kind": "final", "answer": _answer(data)}


def _fail(reason: str) -> dict:
    return {"kind": "fail", "reason": reason}
