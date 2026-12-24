from pathlib import Path


def manifest():
    return {
        "id": "storylight-extract-text",
        "name": "Extract text from PDF",
        "description": "Extract chapters, scenes, and metadata from a PDF book using Storylight's text extraction engine",
        "tags": ["text-extraction", "pdf", "storylight"],
        "version": "1.0.0"
    }


def run(data):
    """Extract text from PDF file and return structured chapter/scene data."""
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object.")
    
    pdf_path = data.get("pdf_path")
    if not pdf_path:
        raise ValueError("Missing 'pdf_path' - path to PDF file required")
    
    pdf_file = Path(pdf_path)
    if not pdf_file.exists():
        raise ValueError(f"PDF file not found: {pdf_path}")
    
    project_id = data.get("project_id")
    if not project_id:
        raise ValueError("Missing 'project_id' - project identifier required")
    
    import urllib.request
    import urllib.parse
    import json
    
    port = data.get("port", 4567)
    base_url = f"http://127.0.0.1:{port}"
    
    with open(pdf_file, "rb") as f:
        pdf_bytes = f.read()
    
    req = urllib.request.Request(
        f"{base_url}/api/pdf",
        data=pdf_bytes,
        headers={
            "X-Project-Id": project_id,
            "X-Filename": pdf_file.name,
            "Content-Type": "application/pdf",
            "X-Storylight-Token": data.get("token", ""),
        },
        method="POST"
    )
    
    with urllib.request.urlopen(req, timeout=300) as response:
        result = json.loads(response.read().decode())
    
    return result
