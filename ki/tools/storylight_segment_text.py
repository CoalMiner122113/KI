def manifest():
    return {
        "id": "storylight-segment-text",
        "name": "Plan chapter scenes",
        "description": "Segment and plan chapter scenes using Storylight's scene planning engine",
        "tags": ["text-segmentation", "scene-planning", "storylight"],
        "version": "1.0.0"
    }


def run(data):
    """Plan scene structure for a chapter."""
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object.")
    
    project_id = data.get("project_id")
    chapter_index = data.get("chapter_index")
    if project_id is not None and chapter_index is None:
        raise ValueError("Missing 'chapter_index' when project_id is provided")
    
    import urllib.request
    import json
    
    port = data.get("port", 4567)
    base_url = f"http://127.0.0.1:{port}"
    
    payload = {
        "projectId": project_id,
        "chapterIndex": chapter_index,
    }
    
    req = urllib.request.Request(
        f"{base_url}/api/plan",
        data=json.dumps(payload).encode(),
        headers={
            "Content-Type": "application/json",
            "X-Storylight-Token": data.get("token", ""),
        },
        method="POST"
    )
    
    with urllib.request.urlopen(req, timeout=300) as response:
        result = json.loads(response.read().decode())
    
    return result
