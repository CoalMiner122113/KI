"""Read-only directory metadata for the KI operator manual."""

from pathlib import Path

from . import creator, creator_repo, ownership


def directories(hub, source, selected=None):
    def locate(key, title, path, origin, description, *, has=None):
        found = path is not None and path.is_dir() and (has is None or (path / has).is_file())
        return {"id": key, "title": title, "path": str(path) if path else None,
                "origin": origin, "available": found, "description": description}

    runtime_default = (Path.home() / "Library/Application Support/KI").resolve()
    project_root = creator_repo.root(hub)
    source = source if source and (source / "AGENTS.md").is_file() and (source / "ki/server.py").is_file() else None
    rows = [
        locate("source", "KI source checkout", source, "Source checkout", "KI code and repository-maintained specs."),
        locate("specs", "KI specifications", source / "specs" if source else None, "Source checkout",
               "Specifications, implementation plans, tasks and verification evidence."),
        locate("creator-root", "Creator project root", project_root,
               "Configured" if hub.config("creator_project_root", None) else "Default",
               "Creator proposes new project checkout paths here."),
        locate("ios", "Storylight iPhone source", source / "ios/StorylightCompanion" if source else None,
               "Source checkout", "The native app and its Xcode project.",
               has="StorylightCompanion.xcodeproj/project.pbxproj"),
        locate("mac-studio", "Storylight Mac source", ownership.catalog_path(hub, "service", "storylight", source) if source else None,
               "Separate checkout", "The Python studio, browser UI and snapshot exporter.",
               has="audiobook-studio/server.py"),
        locate("mac-setup", "MacBook Setup", source.parent / "Macbook Setup" if source else None,
               "Sibling checkout", "Mac setup, local model inventory and OpenCode configuration.", has="README.md"),
        locate("runtime", "KI runtime home", hub.home, "Default" if hub.home == runtime_default else "Configured",
               "The live KI database and other operational state."),
    ]
    projects = creator.projects(hub)
    if selected and any(project["id"] == selected for project in projects):
        project = creator.load(hub, selected)
        checkout = None
        if project.get("repo"):
            try:
                checkout = creator_repo.checkout(project)
            except (OSError, ValueError):
                pass
        entry = locate("project", "Selected Creator project", checkout, "Project checkout", project["title"])
        if checkout:
            files = []
            for name in ("specs/project-spec.md", "specs/project-versions.json"):
                try:
                    if creator_repo.file_path(checkout, name).is_file():
                        files.append(name)
                except (OSError, ValueError):
                    continue
            entry["files"] = files
        rows.insert(3, entry)
    return {"directories": rows, "projects": [{"id": row["id"], "title": row["title"]} for row in projects]}
