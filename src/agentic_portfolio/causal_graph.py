"""Causal event normalization for recorded execution stages.

Only creates edges supported by sequential coordinator ordering or the
recorded engineering sequence. Historical stages lacking parent IDs are
marked inferred_sequence, never asserted as true distributed causality.
"""

import hashlib
from collections.abc import Iterable
from typing import Any


def normalize(record: dict[str, Any]) -> dict[str, Any]:
    """Convert ordered report entries into a graph with inferred sequence edges."""
    run_id = record["run_id"]
    nodes: list[dict[str, Any]] = []

    def add(
        kind: str,
        label: str,
        observation: dict[str, Any],
        parent: str | None = None,
        relation: str | None = None,
    ) -> str:
        index = len(nodes)
        identifier = hashlib.sha256(
            (run_id + "|" + str(index) + "|" + kind + "|" + label).encode()
        ).hexdigest()[:24]
        node = {
            "id": identifier,
            "sequence": index,
            "kind": kind,
            "label": label,
            "observation": observation,
            "parent_id": parent,
            "edge_type": relation,
            "run_id": run_id,
        }
        nodes.append(node)
        return identifier

    root = add("run", "Execution " + run_id, {"state": record.get("state")})
    prev = None
    for stage in record.get("stages", []):
        name = stage.get("name", "unnamed stage")
        branch = (
            "engineering"
            if "engineering" in name
            else "catalog"
            if "catalog" in name
            else "orchestration"
        )
        relation = "recorded_stage_order" if prev is not None else "run_membership"
        identifier = add(branch, name, stage, prev or root, relation)
        prev = identifier
    for system in ("engineering",):
        parent = next(
            (
                n["id"]
                for n in nodes
                if n["kind"] == system and "real_model_to_git" in n["label"]
            ),
            root,
        )
        previous = None
        for event in (record.get(system) or {}).get("events", []):
            identifier = add(
                "tool",
                system + " / " + event.get("stage", "unnamed"),
                event,
                previous or parent,
                "recorded_substage_order" if previous else "stage_membership",
            )
            previous = identifier
    graph = {
        "schema_version": 1,
        "run_id": run_id,
        "nodes": nodes,
        "semantics": "stage-order graph; historical records lack guaranteed causal span IDs",
    }
    verify(graph)
    return graph


def verify(graph: dict[str, Any]) -> bool:
    """Reject duplicate node IDs and parents that do not precede their children."""
    nodes = graph["nodes"]
    known = set()
    for n in nodes:
        if n["id"] in known or (
            n["parent_id"] is not None and n["parent_id"] not in known
        ):
            raise ValueError("duplicate identity, cycle, or non-topological parent")
        known.add(n["id"])
    return True


def native_graph(run_id: str, events: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Transform verified journal events into a graph with observed causal IDs."""
    nodes = []
    ids = set()
    for event in events:
        if event["run_id"] != run_id:
            raise ValueError("cross-run event in native graph")
        identifier = event["event_id"]
        parent = event["parent_id"]
        if identifier in ids or (parent is not None and parent not in ids):
            raise ValueError("duplicate, cyclic or out-of-order native parent")
        ids.add(identifier)
        nodes.append(
            {
                "id": identifier,
                "sequence": event["seq"],
                "kind": event["kind"],
                "label": event["kind"].replace("_", " ")
                + " · "
                + str(event["payload"].get("name", "")),
                "observation": event["payload"],
                "parent_id": parent,
                "edge_type": "native_parent_id" if parent else "native_run_root",
                "run_id": run_id,
                "created_ns": event["created_ns"],
            }
        )
    return {
        "schema_version": 2,
        "run_id": run_id,
        "nodes": nodes,
        "semantics": "native parent IDs recorded at execution time",
    }
