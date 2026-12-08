from __future__ import annotations

import pytest

from engine.app.core.dag import (
    DAGValidationError,
    downstream_tasks,
    parse_workflow,
    ready_tasks,
    topo_order,
)


def _base_workflow():
    return {
        "name": "demo",
        "tasks": [
            {"name": "a", "handler": "etl.extract"},
            {"name": "b", "handler": "etl.transform", "depends_on": ["a"]},
            {"name": "c", "handler": "etl.load", "depends_on": ["b"]},
        ],
    }


def test_parse_valid_workflow_returns_topo_order() -> None:
    wf = parse_workflow(_base_workflow())
    assert wf.name == "demo"
    assert topo_order(wf) == ["a", "b", "c"]


def test_parse_rejects_cycle() -> None:
    data = {
        "name": "cycle",
        "tasks": [
            {"name": "a", "handler": "h", "depends_on": ["c"]},
            {"name": "b", "handler": "h", "depends_on": ["a"]},
            {"name": "c", "handler": "h", "depends_on": ["b"]},
        ],
    }
    with pytest.raises(DAGValidationError, match="cycle"):
        parse_workflow(data)


def test_parse_rejects_unknown_dependency() -> None:
    data = {
        "name": "bad",
        "tasks": [
            {"name": "a", "handler": "h", "depends_on": ["missing"]},
        ],
    }
    with pytest.raises(DAGValidationError, match="unknown task"):
        parse_workflow(data)


def test_parse_rejects_duplicate_task_names() -> None:
    data = {
        "name": "dup",
        "tasks": [
            {"name": "a", "handler": "h1"},
            {"name": "a", "handler": "h2"},
        ],
    }
    with pytest.raises(DAGValidationError, match="Duplicate"):
        parse_workflow(data)


def test_parse_rejects_self_dependency() -> None:
    data = {
        "name": "self",
        "tasks": [
            {"name": "a", "handler": "h", "depends_on": ["a"]},
        ],
    }
    with pytest.raises(DAGValidationError, match="cannot depend on itself"):
        parse_workflow(data)


def test_parse_rejects_empty_tasks() -> None:
    with pytest.raises(DAGValidationError, match="non-empty"):
        parse_workflow({"name": "x", "tasks": []})


def test_parse_merges_edges_into_dependencies() -> None:
    data = {
        "name": "edges",
        "tasks": [
            {"name": "a", "handler": "h"},
            {"name": "b", "handler": "h"},
            {"name": "c", "handler": "h"},
        ],
        "edges": [
            {"from": "a", "to": "c"},
            {"from": "b", "to": "c"},
        ],
    }
    wf = parse_workflow(data)
    task_c = next(t for t in wf.tasks if t.name == "c")
    assert sorted(task_c.depends_on) == ["a", "b"]


def test_ready_tasks_respects_dependencies() -> None:
    wf = parse_workflow(_base_workflow())
    assert ready_tasks(wf, succeeded=set(), running=set(), failed_or_skipped=set()) == ["a"]
    assert ready_tasks(wf, succeeded={"a"}, running=set(), failed_or_skipped=set()) == ["b"]
    assert ready_tasks(wf, succeeded={"a", "b"}, running=set(), failed_or_skipped=set()) == ["c"]


def test_ready_tasks_returns_parallel_nodes() -> None:
    data = {
        "name": "fanout",
        "tasks": [
            {"name": "root", "handler": "h"},
            {"name": "left", "handler": "h", "depends_on": ["root"]},
            {"name": "right", "handler": "h", "depends_on": ["root"]},
            {"name": "join", "handler": "h", "depends_on": ["left", "right"]},
        ],
    }
    wf = parse_workflow(data)
    assert ready_tasks(wf, succeeded={"root"}, running=set(), failed_or_skipped=set()) == ["left", "right"]
    # join not ready until both done
    assert ready_tasks(wf, succeeded={"root", "left"}, running=set(), failed_or_skipped=set()) == ["right"]


def test_downstream_tasks_marks_transitive_children() -> None:
    wf = parse_workflow(_base_workflow())
    assert downstream_tasks(wf, {"a"}) == {"b", "c"}
    assert downstream_tasks(wf, {"b"}) == {"c"}
