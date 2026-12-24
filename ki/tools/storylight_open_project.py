def manifest():
    return {
        "id": "storylight-open-project",
        "name": "Open Storylight project",
        "description": "Open a Storylight project by ID to access its content and metadata",
        "tags": ["project-management", "storylight"],
        "version": "1.0.0"
    }


def run(data):
    """Open a Storylight project by ID."""
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object.")
    
    project_id = data.get("project_id")
    if not project_id:
        raise ValueError("Missing 'project_id' - project identifier required")
    
    embed = data.get("embed", True)
    
    import urllib.request
    import json
    
    port = data.get("port", 4567)
    base_url = f"http://127.0.0.1:{port}"
    
    query = "?embed=1" if embed else ""
    
    req = urllib.request.Request(
        f"{base_url}/api/projects/{project_id}{query}",
        headers={
            "X-Storylight-Token": data.get("token", ""),
        },
        method="GET"
    )
    
    with urllib.request.urlopen(req, timeout=30) as response:
        result = json.loads(response.read().decode())
    
    return result
