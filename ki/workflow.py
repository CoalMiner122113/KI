"""Validated data-flow graphs shared by tool and service workflows."""

import json
import re


NODE_TYPES = {"input", "output", "tool", "model", "service", "condition"}
REF = re.compile(r"\{\{([A-Za-z0-9_.-]+)\}\}")


def default(mode="code"):
    return {
        "version": 1,
        "mode": mode,
        "nodes": [
            {"id": "input", "type": "input", "x": 80, "y": 100, "config": {}},
            {"id": "output", "type": "output", "x": 480, "y": 100, "config": {}},
        ],
        "edges": [{"from": "input", "to": "output", "when": "always"}],
    }


def validate(graph):
    if not isinstance(graph, dict) or graph.get("version") != 1:
        raise ValueError("Workflow must use graph version 1")
    if graph.get("mode", "code") not in ("code", "graph"):
        raise ValueError("Workflow mode must be code or graph")
    nodes, edges = graph.get("nodes"), graph.get("edges")
    if not isinstance(nodes, list) or not 2 <= len(nodes) <= 80:
        raise ValueError("Workflow needs 2 to 80 nodes")
    if not isinstance(edges, list) or len(edges) > 240:
        raise ValueError("Workflow has too many connections")
    by_id = {}
    for node in nodes:
        if not isinstance(node, dict):
            raise ValueError("Workflow nodes must be objects")
        node_id = node.get("id")
        if not isinstance(node_id, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,63}", node_id):
            raise ValueError("Invalid workflow node ID")
        if node_id in by_id:
            raise ValueError("Workflow node IDs must be unique")
        if node.get("type") not in NODE_TYPES:
            raise ValueError("Unknown workflow node type")
        if not isinstance(node.get("config", {}), dict):
            raise ValueError("Workflow node config must be an object")
        config = node.get("config", {})
        if node["type"] == "tool" and (
            not isinstance(config.get("tool"), str)
            or not config.get("tool")
            or type(config.get("version")) is not int
            or config["version"] < 1
        ):
            raise ValueError("Tool nodes need a tool ID and pinned published version")
        if node["type"] == "model" and (
            not isinstance(config.get("model"), str) or not config["model"]
        ):
            raise ValueError("Model nodes need a model ID")
        if node["type"] == "service" and (
            not isinstance(config.get("service"), str)
            or not config.get("service")
            or config.get("action", "status")
            not in ("status", "start", "stop", "restart")
        ):
            raise ValueError("Service nodes need a service ID and supported action")
        if node["type"] == "service" and "version" in config and (
            type(config["version"]) is not int or config["version"] < 1
        ):
            raise ValueError("Pinned services need a published integer version")
        if type(node.get("x", 0)) is not int or type(node.get("y", 0)) is not int:
            raise ValueError("Workflow node positions must be integers")
        by_id[node_id] = node
    if len([n for n in nodes if n["type"] == "input"]) != 1 or len([n for n in nodes if n["type"] == "output"]) != 1:
        raise ValueError("Workflow needs exactly one input and one output node")
    incoming = {node_id: 0 for node_id in by_id}
    outgoing = {node_id: [] for node_id in by_id}
    seen = set()
    for edge in edges:
        if not isinstance(edge, dict) or edge.get("from") not in by_id or edge.get("to") not in by_id:
            raise ValueError("Workflow connection references an unknown node")
        source, target, when = edge["from"], edge["to"], edge.get("when", "always")
        if source == target or (source, target, when) in seen:
            raise ValueError("Workflow contains a duplicate or self connection")
        if when not in ("always", "true", "false"):
            raise ValueError("Condition connection must be always, true, or false")
        if when != "always" and by_id[source]["type"] != "condition":
            raise ValueError("Only condition nodes can create branch connections")
        seen.add((source, target, when))
        incoming[target] += 1
        outgoing[source].append(target)
    ready = [node_id for node_id, count in incoming.items() if count == 0]
    order = []
    while ready:
        node_id = ready.pop()
        order.append(node_id)
        for target in outgoing[node_id]:
            incoming[target] -= 1
            if incoming[target] == 0:
                ready.append(target)
    if len(order) != len(nodes):
        raise ValueError("Workflow connections must be acyclic")
    input_id = next(node_id for node_id, node in by_id.items() if node["type"] == "input")
    reachable, pending = {input_id}, [input_id]
    while pending:
        for target in outgoing[pending.pop()]:
            if target not in reachable:
                reachable.add(target)
                pending.append(target)
    if reachable != set(by_id):
        raise ValueError("Every workflow node must be connected to the input")
    if graph.get("mode") == "graph":
        if not any(n["type"] == "output" and any(e["to"] == n["id"] for e in edges) for n in nodes):
            raise ValueError("Connect the workflow to its output node")
    return order


def _lookup(context, path):
    value = context
    for key in path.split("."):
        if isinstance(value, dict):
            value = value[key]
        elif isinstance(value, list):
            value = value[int(key)]
        else:
            raise ValueError(f"Workflow reference {path} is unavailable")
    return value


def _resolve(value, context):
    if isinstance(value, dict):
        if set(value) == {"$ref"}:
            return _lookup(context, value["$ref"])
        return {key: _resolve(item, context) for key, item in value.items()}
    if isinstance(value, list):
        return [_resolve(item, context) for item in value]
    if isinstance(value, str):
        match = REF.fullmatch(value)
        if match:
            return _lookup(context, match.group(1))
        return REF.sub(lambda match: str(_lookup(context, match.group(1))), value)
    return value


def _permitted(spec, permission):
    if permission not in spec.get("permissions", []):
        raise ValueError(f"Workflow permission required: {permission}")


def execute(hub, graph, data, spec, rid, owner_id, stack=None, *, fixture=None):
    from .schema import validate as validate_value

    order = validate(graph)
    if graph.get("mode", "code") != "graph":
        raise ValueError("This definition is not in workflow mode")
    stack = list(stack or [])
    if owner_id in stack:
        raise ValueError("Workflow tool recursion detected")
    stack.append(owner_id)
    validate_value(data, spec.get("inputs", {"type": "object"}))
    nodes = {node["id"]: node for node in graph["nodes"]}
    edges = graph["edges"]
    outputs = {}
    for node_id in order:
        node = nodes[node_id]
        incoming = [e for e in edges if e["to"] == node_id]
        if node["type"] == "input":
            outputs[node_id] = data
            continue
        connected = []
        for edge in incoming:
            source = edge["from"]
            if source not in outputs:
                continue
            when = edge.get("when", "always")
            value = outputs[source]
            if when != "always" and (value is not (when == "true")):
                continue
            connected.append((source, value))
        if incoming and not connected:
            continue
        upstream = connected[0][1] if len(connected) == 1 else {k: v for k, v in connected}
        context = {"input": data, "nodes": outputs, "upstream": upstream}
        config = _resolve(node.get("config", {}), context)
        kind = node["type"]
        if fixture is not None and kind in ("tool", "model", "service"):
            permission = {"tool": "tool:" + str(config.get("tool")) + ":run",
                          "model": "model:infer",
                          "service": "service:" + str(config.get("service")) + ":" + config.get("action", "status")}
            _permitted(spec, permission[kind])
            if node_id not in fixture.get("nodes", {}):
                raise ValueError(f"Provide a synthetic output for workflow node {node_id}")
            outputs[node_id] = fixture["nodes"][node_id]
            continue
        if kind == "output":
            outputs[node_id] = config.get("value", upstream)
        elif kind == "tool":
            tool_id = config.get("tool")
            _permitted(spec, f"tool:{tool_id}:run")
            tool_input = config.get("input", upstream)
            outputs[node_id] = hub.workflow_tool(tool_id, config.get("version"), tool_input, rid, stack)
        elif kind == "model":
            _permitted(spec, "model:infer")
            prompt = config.get("prompt", "")
            if not isinstance(prompt, str):
                prompt = json.dumps(prompt, ensure_ascii=False)
            messages = config.get("messages") or [{"role": "user", "content": prompt}]
            text = hub.workflow_infer(config.get("model"), messages)
            outputs[node_id] = json.loads(text) if config.get("format") == "json" else text
        elif kind == "service":
            service_id, action = config.get("service"), config.get("action", "status")
            _permitted(spec, f"service:{service_id}:{action}")
            data_value = config.get("data", {})
            outputs[node_id] = (hub.workflow_service(service_id, action, data_value, config["version"])
                                if "version" in config else hub.workflow_service(service_id, action, data_value))
        elif kind == "condition":
            left = config.get("left", upstream)
            right = config.get("right")
            op = config.get("operator", "eq")
            checks = {
                "eq": lambda: left == right,
                "neq": lambda: left != right,
                "contains": lambda: right in left,
                "gt": lambda: left > right,
                "gte": lambda: left >= right,
                "lt": lambda: left < right,
                "lte": lambda: left <= right,
                "truthy": lambda: bool(left),
                "exists": lambda: left is not None,
            }
            if op not in checks:
                raise ValueError("Unknown workflow condition")
            outputs[node_id] = bool(checks[op]())
        else:
            raise ValueError(f"Unsupported workflow node type: {kind}")
    output_node = next(node["id"] for node in graph["nodes"] if node["type"] == "output")
    if output_node not in outputs:
        raise ValueError("Workflow output was not reached")
    result = outputs[output_node]
    validate_value(result, spec.get("outputs", {}))
    return result
