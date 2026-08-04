from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "planner_generator"


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def test_network_primitives_are_confined_to_reference_retrieval_adapter() -> None:
    offenders = []
    for path in tuple((SRC / "reference_corpus").rglob("*.py")) + tuple((SRC / "assets").rglob("*.py")):
        network_imports = {
            name
            for name in _imports(path)
            if name in {"socket", "ssl", "http.client", "urllib.request"}
            or name.startswith("urllib.request.")
        }
        if network_imports and path.name != "retrieval.py":
            offenders.append(path.relative_to(ROOT).as_posix())

    assert offenders == []


def test_compiler_and_renderer_never_import_reference_ingestion_or_http_adapter() -> None:
    for path in (SRC / "product_compiler").rglob("*.py"):
        imports = _imports(path)
        assert not any(name.startswith("planner_generator.reference_corpus.ingestion") for name in imports)
    for path in (SRC / "rendering").rglob("*.py"):
        imports = _imports(path)
        assert not any(name.startswith("planner_generator.reference_corpus") for name in imports)
