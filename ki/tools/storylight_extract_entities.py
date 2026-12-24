def manifest():
    return {
        "id": "storylight-extract-entities",
        "name": "Extract characters and abilities",
        "description": "Extract characters, abilities, and world-building details using Storylight's preprocessing engine",
        "tags": ["entity-extraction", "world-building", "storylight"],
        "version": "1.0.0"
    }


def run(data):
    """Extract characters and world details from a project."""
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object.")
    
    project_id = data.get("project_id")
    if not project_id:
        raise ValueError("Missing 'project_id' - project identifier required")
    
    model = data.get("model", "nemotron-bolt:24gb")
    summary_model = data.get("summary_model")
    summary_prompt = data.get("summary_prompt")
    
    import urllib.request
    import json
    
    port = data.get("port", 4567)
    base_url = f"http://127.0.0.1:{port}"
    
    payload = {
        "projectId": project_id,
        "model": model,
    }
    if summary_model:
        payload["summaryModel"] = summary_model
    if summary_prompt:
        payload["summaryPrompt"] = summary_prompt
    
    req = urllib.request.Request(
        f"{base_url}/api/preprocess",
        data=json.dumps(payload).encode(),
        headers={
            "Content-Type": "application/json",
            "X-Storylight-Token": data.get("token", ""),
        },
        method="POST"
    )
    
    with urllib.request.urlopen(req, timeout=300) as response:
        result = json.loads(response.read().decode())
    
    return {"job": result.get("job"), "status": "preprocessing_started"}
