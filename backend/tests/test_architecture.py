"""
Guard Dependency Boundary for pure engine, catch future imports from disallowed layers
"""

import ast
from pathlib import Path

ALLOWED_ROOTS = {
    "dataclasses",
    "math",
    "typing",
    "enum",
    "collections",
    "__future__",
}
ENGINE_DIR = Path(__file__).resolve().parents[1] / "src" / "volatone" / "engine"


def test_engine_imports_stay_pure() -> None:
    for path in sorted(ENGINE_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level != 0 or node.module is None:
                    continue
                modules = [node.module]
            else:
                continue

            for module in modules:
                root = module.split(".", maxsplit=1)[0]
                allowed = root in ALLOWED_ROOTS or module.startswith("volatone.engine")
                assert allowed, f"{path.name} imports disallowed module {module!r}"
