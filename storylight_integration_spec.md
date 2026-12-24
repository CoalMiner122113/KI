# Storylight Integration Specification

## Objective
Integrate Storylight as a KI service and standalone tools: add its local app server to KI Services, wrap its text-processing and image-generation capabilities as tagged KI tools, and preserve project data and original UI behavior.

---

## Current State

### Repository
- Cloned to: `$HOME/Documents/ChatGPT/KI/storylight`
- macOS compatibility fixes applied:
  - Removed Windows-specific `SO_EXCLUSIVEADDRUSE` socket flag
  - Updated default projects path to `Path.home() / 'AI' / 'Projects' / 'Storylight'`

### Server
- Entry point: `storylight/audiobook-studio/server.py`
- HTTP API on port 4567 (changed from 8765 to avoid conflict with KI's default port)
- Verified responsive: `curl http://127.0.0.1:4567/` returns HTTP 200 OK

### Dependencies
- Required: `pypdf>=5,<7` (installed)
- Runtime: Ollama (text generation), ComfyUI (image generation) — must be present at runtime

### Core Modules
| Module | Purpose |
|--------|---------|
| `server.py` | HTTP API endpoints |
| `reading.py` | PDF extraction, chapter/scene segmentation |
| `world.py` | Character/ability state tracking from summaries |
| `production.py` | Scene image generation (Ollama/ComfyUI pipeline) |
| `characters.py` | Character identity normalization |
| `summaries.py` | Chapter summary prompts and caching |
| `process.py` | Workflow orchestration |

### Available Endpoints (from `server.py`)
- `GET /` — Server health
- `GET /projects` — List projects
- `POST /projects` — Create new project
- `GET /projects/{id}` — Get project details
- `PUT /projects/{id}` — Update project
- `DELETE /projects/{id}` — Delete project
- `POST /projects/{id}/read` — Extract text from PDF
- `POST /projects/{id}/summarize` — Generate chapter summaries
- `POST /projects/{id}/characters` — Extract characters from text
- `POST /projects/{id}/scenes` — Segment into scenes
- `POST /projects/{id}/images/suggest` — Suggest scene images (Ollama)
- `POST /projects/{id}/images/render` — Generate images (ComfyUI)

---

## Integration Plan

### 1. Service Manifest (KI Services)

**Location:** Add to KI service registry (follow existing `service.py` pattern)

**Manifest fields:**
```json
{
  "id": "storylight",
  "name": "Storylight App Server",
  "port": 4567,
  "start_command": [
    "python",
    "$HOME/Documents/ChatGPT/KI/storylight/audiobook-studio/server.py",
    "--port", "4567"
  ],
  "dependency_checks": [
    {
      "type": "command",
      "command": ["python3", "--version"],
      "pattern": "Python 3\\.1[0-9]"
    },
    {
      "type": "module",
      "name": "pypdf",
      "min_version": "5.0.0",
      "max_version": "7.0.0"
    }
  ],
  "health_endpoint": "/",
  "health_status": 200,
  "projects_root": "$HOME/Documents/ChatGPT/KI/storylight/projects"
}
```

**Service controls:**
- `start` — Launch server if not running, verify dependencies
- `stop` — Terminate server process
- `restart` — Stop then start
- `status` — Check port 4567 listener, validate `/` endpoint

**State tracking:**
- Store PID and launch token in KI config
- Validate ownership on stop/restart
- Log output to `ki/storylight.log`

---

### 2. Standalone Tool Wrappers

Each tool tagged with capability and dependency metadata:

#### Tool: `storylight-pdf-extract`
- **Capability tag:** `text-extraction`
- **Description:** Extract text from PDF using Storylight's reading module
- **Input:**
  ```json
  {
    "project_id": "string (required)",
    "pdf_path": "string (required, path to PDF file)"
  }
  ```
- **Output:**
  ```json
  {
    "text": "string (extracted text)",
    "chapters": [
      {
        "title": "string",
        "start": "integer (byte offset)",
        "end": "integer (byte offset)"
      }
    ]
  }
  ```
- **Dependencies:** `pypdf`
- **Endpoint:** `POST /projects/{id}/read`

#### Tool: `storylight-summarize-chapters`
- **Capability tag:** `summarization`
- **Description:** Generate summaries for all chapters in project
- **Input:**
  ```json
  {
    "project_id": "string (required)",
    "model": "string (optional, default: 'ollama')",
    "max_length": "integer (optional, default: 512)"
  }
  ```
- **Output:**
  ```json
  {
    "summaries": [
      {
        "chapter_index": "integer",
        "summary": "string",
        "cached": "boolean"
      }
    ]
  }
  ```
- **Dependencies:** `pypdf`, `ollama` (if model='ollama')
- **Endpoint:** `POST /projects/{id}/summarize`

#### Tool: `storylight-extract-characters`
- **Capability tag:** `entity-extraction`
- **Description:** Identify and normalize characters from project text
- **Input:**
  ```json
  {
    "project_id": "string (required)",
    "method": "string (optional, 'world' or 'characters')"
  }
  ```
- **Output:**
  ```json
  {
    "characters": [
      {
        "name": "string",
        "aliases": ["string"],
        "traits": ["string"]
      }
    ]
  }
  ```
- **Dependencies:** None (uses local text analysis)
- **Endpoint:** `POST /projects/{id}/characters`

#### Tool: `storylight-segment-scenes`
- **Capability tag:** `text-segmentation`
- **Description:** Split chapters into scenes based on narrative breaks
- **Input:**
  ```json
  {
    "project_id": "string (required)",
    "threshold": "float (optional, 0.0-1.0, default: 0.7)"
  }
  ```
- **Output:**
  ```json
  {
    "scenes": [
      {
        "chapter_index": "integer",
        "start_line": "integer",
        "end_line": "integer",
        "summary": "string (optional)"
      }
    ]
  }
  ```
- **Dependencies:** None
- **Endpoint:** `POST /projects/{id}/scenes`

#### Tool: `storylight-suggest-images`
- **Capability tag:** `image-suggestion`
- **Description:** Suggest scene images using Ollama (text-to-description)
- **Input:**
  ```json
  {
    "project_id": "string (required)",
    "scene_indices": "array of integers (optional, default: all)",
    "model": "string (optional, default: 'llama3.2-vision')"
  }
  ```
- **Output:**
  ```json
  {
    "suggestions": [
      {
        "scene_index": "integer",
        "prompt": "string (image generation prompt)",
        "confidence": "float"
      }
    ]
  }
  ```
- **Dependencies:** `ollama`
- **Endpoint:** `POST /projects/{id}/images/suggest`

#### Tool: `storylight-render-images`
- **Capability tag:** `image-generation`
- **Description:** Generate images using ComfyUI from prompts
- **Input:**
  ```json
  {
    "project_id": "string (required)",
    "suggestions": "array of {scene_index, prompt} (required)",
    "workflow": "string (optional, ComfyUI workflow name)"
  }
  ```
- **Output:**
  ```json
  {
    "images": [
      {
        "scene_index": "integer",
        "image_path": "string (path to generated image)",
        "status": "success|failed",
        "error": "string (optional)"
      }
    ]
  }
  ```
- **Dependencies:** `comfyui` (running on default port 8188)
- **Endpoint:** `POST /projects/{id}/images/render`

#### Tool: `storylight-list-projects`
- **Capability tag:** `project-management`
- **Description:** List all Storylight projects
- **Input:** None
- **Output:**
  ```json
  {
    "projects": [
      {
        "id": "string",
        "name": "string",
        "pdf_path": "string (optional)",
        "created_at": "ISO 8601 timestamp"
      }
    ]
  }
  ```
- **Dependencies:** None
- **Endpoint:** `GET /projects`

#### Tool: `storylight-create-project`
- **Capability tag:** `project-management`
- **Description:** Create new Storylight project
- **Input:**
  ```json
  {
    "name": "string (required)",
    "pdf_path": "string (optional)"
  }
  ```
- **Output:**
  ```json
  {
    "project_id": "string",
    "name": "string",
    "created_at": "ISO 8601 timestamp"
  }
  ```
- **Dependencies:** None
- **Endpoint:** `POST /projects`

---

### 3. Dependency Management

**Tool-level dependency declarations:**
- Each tool manifest includes `dependencies` field listing runtime requirements
- KI checks dependencies before executing tool:
  - `pypdf`: Version range 5.x
  - `ollama`: Running server on port 11434
  - `comfyui`: Running server on port 8188

**User guidance:**
- Missing dependencies trigger clear error messages:
  - "Install Ollama and verify it's running on port 11434"
  - "Install ComfyUI and verify it's running on port 8188"
  - "Install pypdf>=5,<7"

---

### 4. Project Data Preservation

**Storage:**
- Storylight projects stored in: `$HOME/Documents/ChatGPT/KI/storylight/projects/`
- KI does not migrate or restructure project data
- Original file formats preserved (PDFs, JSON metadata, generated images)

**UI:**
- Storylight's original web UI accessible at `http://127.0.0.1:4567/`
- KI integration adds API/tool layer without replacing UI
- Users can choose: use KI tools for automation OR Storylight UI for manual work

---

### 5. Tool Tagging & Discovery

**Tags system:**
| Tag | Purpose |
|-----|---------|
| `text-extraction` | PDF-to-text conversion |
| `summarization` | Chapter summary generation |
| `entity-extraction` | Character/ability extraction |
| `text-segmentation` | Scene/chapter boundary detection |
| `image-suggestion` | AI-driven image prompt generation |
| `image-generation` | ComfyUI image rendering |
| `project-management` | Project CRUD operations |

**KI tool catalog:**
- All Storylight tools appear under `storylight-*` namespace
- Tags searchable in tool library
- Filters: `tag:image-generation`, `tag:summarization`, etc.

---

## Implementation Steps

1. **Create service manifest**
   - Define start/stop/status commands
   - Add dependency checks (pypdf version, Ollama/ComfyUI availability)
   - Integrate with KI service registry

2. **Implement tool wrappers**
   - Create 8 tool files in `ki/tools/` (or appropriate location)
   - Each tool: `manifest()` + `run(data)` functions
   - HTTP calls to Storylight server on port 4567
   - Error handling for network failures, missing dependencies

3. **Testing**
   - Start Storylight server
   - Verify health endpoint
   - Create test project, upload sample PDF
   - Run each tool, validate outputs

4. **Documentation**
   - Add Storylight integration guide
   - Link to Ollama/ComfyUI setup instructions
   - Note: depends on external services for AI features

---

## Open Questions

1. Should KI manage Ollama/ComfyUI as additional services, or expect them pre-installed?
2. Should Storylight project root be configurable in KI settings, or fixed as above?
3. Any tools need UI (modal, sidebar) or are all API-only?
4. How to handle Storylight's approval workflow for generated images?

---

## Next Action

Review this spec, then implement approved design.
