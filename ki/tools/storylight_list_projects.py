def manifest():
    return {
        "id": "storylight-list-projects",
        "name": "List Storylight projects",
        "description": "List all Storylight projects available in the project directory",
        "tags": ["project-management", "storylight"],
        "version": "1.0.0"
    }


def run(data):
    """List all Storylight projects."""
    import urllib.request
    import json
    
    port = data.get("port", 4567)
    base_url = f"http://127.0.0.1:{port}"
    
    req = urllib.request.Request(
        f"{base_url}/api/projects",
        headers={
            "X-Storylight-Token": data.get("token", ""),
        },
        method="GET"
    )
    
    with urllib.request.urlopen(req, timeout=30) as response:
        result = json.loads(response.read().decode())
    
    return result
