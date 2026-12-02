"""Registered, read-only tools with validated parameters and results."""

import asyncio
import ast
import json
import math
import operator
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Callable

from pydantic import Field, ValidationError

from agentlab.contracts import LabError, StrictModel, ToolCall

DATA_ROOT = Path(__file__).resolve().parents[1] / "data"
ShortText = Annotated[str, Field(min_length=1, max_length=200)]
LocalName = Annotated[str, Field(min_length=1, max_length=120)]


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: type[StrictModel]
    execute: Callable
    timeout: float = 2.0


class Registry:
    def __init__(self, tools: list[Tool]):
        self.tools = {tool.name: tool for tool in tools}
        if len(self.tools) != len(tools):
            raise ValueError("Tool names must be unique")

    def restrict(self, names: list[str] | None) -> "Registry":
        if names is None:
            return self
        return Registry([tool for tool in self.tools.values() if tool.name in names])

    def schemas(self) -> list[dict]:
        return [
            {"name": tool.name, "description": tool.description,
             "parameters": tool.parameters.model_json_schema()}
            for tool in self.tools.values()
        ]

    async def execute(self, call: ToolCall) -> dict:
        tool = self.tools.get(call.name)
        if tool is None:
            return {"ok": False, "code": "unknown_tool", "message": "Tool is not registered"}
        try:
            args = tool.parameters.model_validate(call.arguments)
        except ValidationError as exc:
            fields = [".".join(map(str, item["loc"])) for item in exc.errors()]
            return {"ok": False, "code": "invalid_arguments", "message": "Check tool parameters",
                    "fields": fields}
        try:
            async with asyncio.timeout(tool.timeout):
                result = await asyncio.to_thread(tool.execute, args)
            json.dumps(result, allow_nan=False)
            return {"ok": True, "data": result}
        except TimeoutError:
            return {"ok": False, "code": "tool_timeout", "message": "Tool timed out"}
        except LabError as exc:
            return {"ok": False, "code": exc.code, "message": str(exc)}
        except Exception:
            return {"ok": False, "code": "tool_error", "message": "Tool execution failed"}


class Calculation(StrictModel):
    expression: Annotated[str, Field(min_length=1, max_length=200)]


class Search(StrictModel):
    text: Annotated[str, Field(max_length=16_000)]
    query: ShortText


class Document(StrictModel):
    file: LocalName
    query: ShortText | None = None


class Query(StrictModel):
    file: LocalName
    path: ShortText


class Statistics(StrictModel):
    text: Annotated[str, Field(max_length=16_000)]


BINARY_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
}
UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def _number(node: ast.AST) -> int | float:
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        result = node.value
    elif isinstance(node, ast.BinOp) and type(node.op) in BINARY_OPS:
        result = BINARY_OPS[type(node.op)](_number(node.left), _number(node.right))
    elif isinstance(node, ast.UnaryOp) and type(node.op) in UNARY_OPS:
        result = UNARY_OPS[type(node.op)](_number(node.operand))
    else:
        raise ValueError
    if not math.isfinite(result) or abs(result) > 10**18:
        raise ValueError
    return result


def calculate(args: Calculation) -> dict:
    try:
        tree = ast.parse(args.expression.strip(), mode="eval")
        if sum(1 for _ in ast.walk(tree)) > 64:
            raise ValueError
        return {"value": _number(tree.body)}
    except (SyntaxError, ValueError, ArithmeticError, RecursionError) as exc:
        raise LabError("invalid_expression", "Use bounded arithmetic with nonzero divisors") from exc


def _read(root: Path, name: str, suffix: str) -> str:
    # Only named fixtures are addressable. Resolve symlinks before checking containment.
    if not re.fullmatch(r"[a-zA-Z0-9_-]+\." + suffix, name):
        raise LabError("invalid_path", "Use a fixture filename inside the experiment directory")
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise LabError("invalid_path", "Fixture resolves outside the experiment directory")
    if not path.is_file():
        raise LabError("fixture_missing", "Fixture file was not found")
    with path.open("rb") as source:
        content = source.read(16_001)
    if len(content) > 16_000:
        raise LabError("fixture_too_large", "Fixture exceeds the read limit")
    return content.decode("utf-8").replace("\r\n", "\n")


def search(args: Search) -> dict:
    query = args.query.casefold()
    matches = [
        {"line": index, "text": line}
        for index, line in enumerate(args.text.splitlines(), 1)
        if query in line.casefold()
    ]
    return {"matches": matches[:20], "match_count": len(matches)}


def document(args: Document, root: Path) -> dict:
    content = _read(root, args.file, "txt")
    if args.query is None:
        return {"file": args.file, "text": content}
    return {"file": args.file, **search(Search(text=content, query=args.query))}


def query_json(args: Query, root: Path) -> dict:
    if args.file != "catalog.json":
        raise LabError("invalid_path", "Use the catalog.json experiment fixture")
    value = json.loads(_read(root, args.file, "json"))
    try:
        for key in args.path.split("."):
            if isinstance(value, list) and re.fullmatch(r"[0-9]+", key):
                value = value[int(key)]
            elif isinstance(value, dict):
                value = value[key]
            else:
                raise KeyError
    except (KeyError, IndexError) as exc:
        raise LabError("missing_key", "JSON path does not exist") from exc
    return {"value": value}


def statistics(args: Statistics) -> dict:
    return {"words": len(args.text.split()), "characters": len(args.text),
            "lines": len(args.text.splitlines())}


def default_registry(root: Path = DATA_ROOT) -> Registry:
    root = root.resolve()
    documents = (root / "documents").resolve()
    if not documents.is_relative_to(root):
        raise ValueError("Documents directory resolves outside the experiment directory")
    return Registry([
        Tool("calculator", "Evaluate arithmetic using +, -, *, /, //, %, and parentheses.",
             Calculation, calculate),
        Tool("text_search", "Find lines containing a case-insensitive literal query.", Search, search),
        Tool("document_lookup", "Read a packaged .txt fixture or find matching lines. "
             "Fixtures: observatory.txt, seed-bank.txt, relay.txt.",
             Document, lambda args: document(args, documents)),
        Tool("json_query", "Read a dot-separated path in catalog.json. List indices start at zero.",
             Query, lambda args: query_json(args, root)),
        Tool("text_statistics", "Count whitespace-separated words, characters and lines.",
             Statistics, statistics),
    ])
