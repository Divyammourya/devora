"""Stack detection from manifests and file extensions."""

from __future__ import annotations

import json
from pathlib import Path

from devora.schemas.project import StackInfo

LANGUAGE_BY_SUFFIX = {
    ".py": "Python", ".ts": "TypeScript", ".tsx": "TypeScript", ".js": "JavaScript",
    ".jsx": "JavaScript", ".rs": "Rust", ".go": "Go", ".java": "Java",
    ".rb": "Ruby", ".css": "CSS", ".html": "HTML", ".sql": "SQL", ".md": "Markdown",
    ".toml": "TOML", ".json": "JSON", ".yml": "YAML", ".yaml": "YAML",
}

MANIFESTS = {
    "package.json": "Node",
    "pyproject.toml": "Python",
    "requirements.txt": "Python",
    "Cargo.toml": "Rust",
    "go.mod": "Go",
    "Dockerfile": "Docker",
    "docker-compose.yml": "Docker",
}


class ProjectAnalyzer:
    """Summarises what a project is made of."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def analyze(self, files: list[str]) -> StackInfo:
        languages: dict[str, int] = {}
        for relative in files:
            language = LANGUAGE_BY_SUFFIX.get(Path(relative).suffix.lower())
            if language:
                languages[language] = languages.get(language, 0) + 1

        manifests = [name for name in MANIFESTS if (self.root / name).exists()]
        frameworks: set[str] = set()

        package_json = self.root / "package.json"
        if package_json.exists():
            try:
                data = json.loads(package_json.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                data = {}
            deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
            for name, label in (
                ("react", "React"), ("vite", "Vite"), ("tailwindcss", "Tailwind CSS"),
                ("@tauri-apps/api", "Tauri"), ("monaco-editor", "Monaco Editor"),
            ):
                if name in deps:
                    frameworks.add(label)

        pyproject = self.root / "pyproject.toml"
        requirements = self.root / "requirements.txt"
        python_deps = ""
        if pyproject.exists():
            python_deps += pyproject.read_text(encoding="utf-8", errors="replace").lower()
        if requirements.exists():
            python_deps += requirements.read_text(encoding="utf-8", errors="replace").lower()
        for needle, label in (
            ("fastapi", "FastAPI"), ("sqlalchemy", "SQLAlchemy"),
            ("pydantic", "Pydantic"), ("pytest", "pytest"), ("uvicorn", "Uvicorn"),
        ):
            if needle in python_deps:
                frameworks.add(label)

        return StackInfo(
            languages=dict(sorted(languages.items(), key=lambda kv: -kv[1])),
            frameworks=sorted(frameworks),
            manifests=manifests,
            file_count=len(files),
        )
