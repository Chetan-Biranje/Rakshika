"""Safe workflow graph validation. Definitions are data, never executable code."""
from collections import defaultdict, deque
from typing import Any

ALLOWED_NODE_TYPES = {
    "trigger.manual",
    "approval.request",
    "notification.enqueue",
    "task.create",
    "webhook.request",
}
MAX_NODES = 100
MAX_EDGES = 300


class WorkflowValidationError(ValueError):
    def __init__(self, errors: list[str]) -> None:
        self.errors = errors
        super().__init__("Workflow definition is invalid.")


def validate_workflow(definition: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    nodes = definition.get("nodes")
    edges = definition.get("edges", [])
    if not isinstance(nodes, list) or not nodes:
        raise WorkflowValidationError(["nodes must be a non-empty array."])
    if len(nodes) > MAX_NODES:
        raise WorkflowValidationError([f"Workflow cannot exceed {MAX_NODES} nodes."])
    if not isinstance(edges, list):
        errors.append("edges must be an array.")
        edges = []
    if len(edges) > MAX_EDGES:
        raise WorkflowValidationError([f"Workflow cannot exceed {MAX_EDGES} edges."])

    node_ids: list[str] = []
    for index, node in enumerate(nodes):
        if not isinstance(node, dict):
            errors.append(f"nodes[{index}] must be an object.")
            continue
        node_id = node.get("id")
        node_type = node.get("type")
        if not isinstance(node_id, str) or not node_id.strip() or len(node_id) > 80:
            errors.append(f"nodes[{index}].id must be a non-empty string up to 80 characters.")
        else:
            node_ids.append(node_id)
        if not isinstance(node_type, str) or node_type not in ALLOWED_NODE_TYPES:
            errors.append(f"nodes[{index}].type is not supported.")
        if not isinstance(node.get("config", {}), dict):
            errors.append(f"nodes[{index}].config must be an object.")
    if len(node_ids) != len(set(node_ids)):
        errors.append("Node IDs must be unique.")

    known = set(node_ids)
    adjacency: dict[str, list[str]] = defaultdict(list)
    indegree = {node_id: 0 for node_id in known}
    for index, edge in enumerate(edges):
        if not isinstance(edge, dict):
            errors.append(f"edges[{index}] must be an object.")
            continue
        source, target = edge.get("from"), edge.get("to")
        if not isinstance(source, str) or not isinstance(target, str) or source not in known or target not in known:
            errors.append(f"edges[{index}] must reference existing node IDs.")
            continue
        if source == target:
            errors.append(f"edges[{index}] cannot connect a node to itself.")
            continue
        adjacency[source].append(target)
        indegree[target] += 1
    if errors:
        raise WorkflowValidationError(errors)

    queue = deque(node_id for node_id, degree in indegree.items() if degree == 0)
    visited = 0
    while queue:
        current = queue.popleft()
        visited += 1
        for target in adjacency[current]:
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)
    if visited != len(known):
        raise WorkflowValidationError(["Workflow graph must be acyclic."])

    return {
        "valid": True,
        "node_count": len(nodes),
        "edge_count": len(edges),
        "node_types": sorted({node["type"] for node in nodes}),
        "execution_mode": "queued_data_only",
    }
