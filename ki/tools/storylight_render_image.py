def manifest():
    return {
        "id": "storylight-render-image",
        "name": "Render scene images",
        "description": "Generate scene images using Storylight's ComfyUI integration",
        "tags": ["image-generation", "scene-visualization", "storylight"],
        "version": "1.0.0"
    }


def run(data):
    """Render an image for a specific production."""
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object.")
    
    project_id = data.get("project_id")
    production_id = data.get("production_id")
    
    if not all([project_id, production_id]):
        raise ValueError("Missing required fields: project_id, production_id")
    
    import urllib.request
    import json
    
    port = data.get("port", 4567)
    base_url = f"http://127.0.0.1:{port}"
    
    payload = {
        "projectId": project_id,
        "productionId": production_id,
    }
    
    req = urllib.request.Request(
        f"{base_url}/api/production/render",
        data=json.dumps(payload).encode(),
        headers={
            "Content-Type": "application/json",
            "X-Storylight-Token": data.get("token", ""),
        },
        method="POST"
    )
    
    with urllib.request.urlopen(req, timeout=300) as response:
        result = json.loads(response.read().decode())
    
    return {"job": result.get("job"), "status": "image_render_started"}
