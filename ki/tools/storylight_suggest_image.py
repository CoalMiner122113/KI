def manifest():
    return {
        "id": "storylight-suggest-image",
        "name": "Suggest scene image prompts",
        "description": "Generate image generation prompts for scenes using Storylight's image suggestion engine",
        "tags": ["image-suggestion", "scene-visualization", "storylight"],
        "version": "1.0.0"
    }


def run(data):
    """Suggest image prompts for a specific scene."""
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object.")
    
    project_id = data.get("project_id")
    chapter_index = data.get("chapter_index")
    scene_index = data.get("scene_index")
    
    if not all([project_id, chapter_index is not None, scene_index is not None]):
        raise ValueError("Missing required fields: project_id, chapter_index, scene_index")
    
    model = data.get("model", "nemotron-bolt:24gb")
    
    import urllib.request
    import json
    
    port = data.get("port", 4567)
    base_url = f"http://127.0.0.1:{port}"
    
    payload = {
        "projectId": project_id,
        "chapterIndex": chapter_index,
        "sceneIndex": scene_index,
        "model": model,
    }
    
    req = urllib.request.Request(
        f"{base_url}/api/production/plan",
        data=json.dumps(payload).encode(),
        headers={
            "Content-Type": "application/json",
            "X-Storylight-Token": data.get("token", ""),
        },
        method="POST"
    )
    
    with urllib.request.urlopen(req, timeout=300) as response:
        result = json.loads(response.read().decode())
    
    return {"job": result.get("job"), "status": "image_suggestion_started"}
