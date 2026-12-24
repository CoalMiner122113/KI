import re
import ast
import json


def run(data):
    # Validate id
    tool_id = data.get("id", "")
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", tool_id):
        raise ValueError("Invalid id")
    if tool_id in ("new", "tool-builder", ""):
        raise ValueError("Invalid id")

    brief = data.get("brief", "").strip()
    if not brief:
        raise ValueError("Brief must not be blank")

    sample = data.get("sample")
    expected = data.get("expected")
    spec = data.get("spec", {})

    # Prepare prompt for tool builder
    prompt = (
        f"Create a Python tool with id '{tool_id}' based on this brief: {brief}\n"
        "Use only Python standard library and define a synchronous run(data) function. Return the result from that function. Implement the general rule for other valid inputs.\n"
        "Input sample: " + json.dumps(sample) + "\n"
        "Expected output: " + json.dumps(expected) + "\n"
        "Tool specification: " + json.dumps(spec) + "\n"
        "Return only a JSON object with keys: code (string of Python source), input_schema, output_schema.\n"
        "Schemas must be JSON Schema-like with only: type, properties, required, items, additionalProperties, description.\n"
        "Omit complex schema if unsure. Do not include any explanation or markdown outside the JSON."
    )

    # Call infer
    try:
        reply = infer([{"role": "user", "content": prompt}])  # noqa: F821 - supplied by KI
    except Exception as e:
        raise ValueError(f"infer failed: {e}")

    # Parse reply as JSON (handle optional code fences)
    reply = reply.strip()
    if reply.startswith("```json"):
        reply = reply[7:]
    if reply.endswith("```"):
        reply = reply[:-3]
    reply = reply.strip()

    try:
        result = json.loads(reply)
    except json.JSONDecodeError:
        raise ValueError("Invalid reply: not valid JSON")

    # Validate structure
    if not isinstance(result, dict):
        raise ValueError("Reply must be a JSON object")
    if (
        "code" not in result
        or "input_schema" not in result
        or "output_schema" not in result
    ):
        raise ValueError(
            "Reply missing required keys: code, input_schema, output_schema"
        )

    code = result["code"]
    input_schema = result["input_schema"]
    output_schema = result["output_schema"]

    # Validate code: parse with ast, require top-level def run with one parameter
    try:
        tree = ast.parse(code)
    except SyntaxError:
        raise ValueError("Generated code is not valid Python")

    run_def = None
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == "run":
            # Must have exactly one positional arg (no *args, no **kwargs)
            args = node.args
            if (
                len(args.args) == 1
                and not args.vararg
                and not args.kwarg
                and not args.kwonlyargs
            ):
                run_def = node
                break

    if run_def is None:
        raise ValueError("Generated code must define a top-level function 'run(data)'")

    # Return final draft
    return {
        "id": tool_id,
        "draft": {
            "code": code,
            "input_schema": input_schema,
            "output_schema": output_schema,
            "sample": sample,
            "expected": expected,
            "network": False,
            "sensitive": False,
                "spec": spec,
        },
    }
