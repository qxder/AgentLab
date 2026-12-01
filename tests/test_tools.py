import asyncio

import pytest

from agentlab.contracts import ToolCall
from agentlab.tools import default_registry


def execute(name, **arguments):
    return asyncio.run(default_registry().execute(ToolCall(kind="tool", name=name, arguments=arguments)))


@pytest.mark.parametrize("expression", ["open('a')", "x + 1", "2 ** 1000", "1e309", "1 / 0", "True"])
def test_calculator_limits(expression):
    assert execute("calculator", expression=expression)["code"] == "invalid_expression"


@pytest.mark.parametrize("name", ["../relay.txt", "..\\relay.txt", "C:\\relay.txt", "/relay.txt", "relay.txt:ads"])
def test_document_paths(name):
    assert execute("document_lookup", file=name)["code"] == "invalid_path"


def test_evaluator_data_cannot_be_queried():
    assert execute("json_query", file="basic.json", path="cases.0.answer")["code"] == "invalid_path"


def test_document_symlink_escape(tmp_path):
    outside = tmp_path / "private.txt"
    outside.write_text("private", encoding="utf-8")
    root = tmp_path / "data"
    documents = root / "documents"
    documents.mkdir(parents=True)
    try:
        (documents / "escape.txt").symlink_to(outside)
    except OSError:
        pytest.skip("The host does not allow symlinks")
    tool = ToolCall(kind="tool", name="document_lookup", arguments={"file": "escape.txt"})
    assert asyncio.run(default_registry(root).execute(tool))["code"] == "invalid_path"


def test_document_resolved_target_must_stay_under_root(tmp_path, monkeypatch):
    from pathlib import Path

    root = tmp_path / "data"
    documents = root / "documents"
    documents.mkdir(parents=True)
    outside = tmp_path / "private.txt"
    outside.write_text("private", encoding="utf-8")
    registry = default_registry(root)
    resolve = Path.resolve

    def resolve_fixture(path, **kwargs):
        return outside if path.name == "escape.txt" else resolve(path, **kwargs)

    monkeypatch.setattr(Path, "resolve", resolve_fixture)
    tool = ToolCall(kind="tool", name="document_lookup", arguments={"file": "escape.txt"})
    assert asyncio.run(registry.execute(tool))["code"] == "invalid_path"


def test_strict_parameter_validation():
    assert execute("calculator", expression=12)["code"] == "invalid_arguments"
    assert execute("calculator", expression="2+3", shell="cmd")["code"] == "invalid_arguments"
    assert execute("shell")["code"] == "unknown_tool"


def test_text_search_matches_literal_and_casefolds():
    result = execute("text_search", text="12 m\n5.0 m\n5x0 m\n5.0 M", query="5.0 m")
    assert result["data"]["matches"] == [{"line": 2, "text": "5.0 m"}, {"line": 4, "text": "5.0 M"}]
