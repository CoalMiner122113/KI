def manifest():
    return {
        "id": "storylight-summarize",
        "name": "Summarize book with AI",
        "description": "Generate chapter summaries using Storylight's AI summarization engine",
        "tags": ["summarization", "ai", "storylight"],
        "version": "1.0.0"
    }


def run(data):
    """Generate chapter summaries for a project."""
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object.")
    
    project_id = data.get("project_id")
    if not project_id:
        raise ValueError("Missing 'project_id' - project identifier required")
    
    model = data.get("model", "nemotron-bolt:24gb")
    prompt = data.get("prompt")
    
    import urllib.request
    import json
    
    port = data.get("port", 4567)
    base_url = f"http://127.0.0.1:{port}"
    
    payload = {
        "projectId": project_id,
        "summaryModel": model,
    }
    if prompt:
        payload["summaryPrompt"] = prompt
    
    req = urllib.request.Request(
        f"{base_url}/api/summarize",
        data=json.dumps(payload).encode(),
        headers={
            "Content-Type": "application/json",
            "X-Storylight-Token": data.get("token", ""),
        },
        method="POST"
    )
    
    with urllib.request.urlopen(req, timeout=300) as response:
        result = json.loads(response.read().decode())
    
    return {"job": result.get("job"), "status": "summarization_started"}
