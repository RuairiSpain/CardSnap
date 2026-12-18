"""Stdlib-only static checks for environments without ruff/mypy (a rough pyflakes subset):

- every file compiles;
- `from app.x import name` / `import app.x as m` resolve to existing modules and top-level names;
- `m.attr` on imported first-party modules refers to an existing top-level name;
- names loaded in a module are bound somewhere in it (or are builtins);
- unused imports in first-party modules.

Usage: python tools/check_static.py
"""

from __future__ import annotations

import ast
import builtins
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TARGETS = ["app", "tests", "alembic", "scripts", "tools", "function_app.py"]


def module_path(module: str) -> Path | None:
    parts = module.split(".")
    base = ROOT.joinpath(*parts)
    if base.with_suffix(".py").is_file():
        return base.with_suffix(".py")
    if (base / "__init__.py").is_file():
        return base / "__init__.py"
    return None


_TOP_CACHE: dict[Path, set[str]] = {}


def top_level_names(path: Path) -> set[str]:
    if path in _TOP_CACHE:
        return _TOP_CACHE[path]
    tree = ast.parse(path.read_text())
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node in tree.body:
            names.add(node.name)
    for node in tree.body:
        for sub in ast.walk(node) if isinstance(node, (ast.If, ast.Try)) else [node]:
            if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(sub.name)
            elif isinstance(sub, ast.Assign):
                for t in sub.targets:
                    names.update(n.id for n in ast.walk(t) if isinstance(n, ast.Name))
            elif isinstance(sub, ast.AnnAssign) and isinstance(sub.target, ast.Name):
                names.add(sub.target.id)
            elif isinstance(sub, (ast.Import, ast.ImportFrom)):
                for alias in sub.names:
                    names.add((alias.asname or alias.name).split(".")[0])
    if path.name == "__init__.py":
        names.update(p.stem for p in path.parent.glob("*.py"))
        names.update(p.name for p in path.parent.iterdir() if p.is_dir())
    _TOP_CACHE[path] = names
    return names


def bound_names(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            names.add(node.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                names.add((alias.asname or alias.name).split(".")[0])
        elif isinstance(node, ast.ExceptHandler) and node.name:
            names.add(node.name)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            names.update(node.names)
        elif isinstance(node, ast.MatchAs) and node.name:
            names.add(node.name)
        elif isinstance(node, ast.TypeVar):
            names.add(node.name)
    return names


def check_file(path: Path) -> list[str]:
    rel = path.relative_to(ROOT)
    source = path.read_text()
    try:
        tree = ast.parse(source, filename=str(path))
        compile(source, str(path), "exec")
    except SyntaxError as exc:
        return [f"{rel}:{exc.lineno}: syntax error: {exc.msg}"]
    problems: list[str] = []
    first_party_modules: dict[str, Path] = {}
    imported: dict[str, int] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.level == 0 and node.module.split(".")[0] in ("app", "tests"):
            target = module_path(node.module)
            if target is None:
                problems.append(f"{rel}:{node.lineno}: module not found: {node.module}")
                continue
            names = top_level_names(target)
            for alias in node.names:
                sub = module_path(f"{node.module}.{alias.name}")
                if sub is not None:
                    first_party_modules[alias.asname or alias.name] = sub
                elif alias.name not in names:
                    problems.append(f"{rel}:{node.lineno}: {node.module} has no name {alias.name!r}")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".")[0] == "app":
                    target = module_path(alias.name)
                    if target is None:
                        problems.append(f"{rel}:{node.lineno}: module not found: {alias.name}")
                    elif alias.asname:
                        first_party_modules[alias.asname] = target
        if isinstance(node, (ast.Import, ast.ImportFrom)) and node in getattr(tree, "body", []):
            for alias in node.names:
                if alias.name != "annotations":
                    imported[(alias.asname or alias.name).split(".")[0]] = node.lineno
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in first_party_modules:
            target = first_party_modules[node.value.id]
            if node.attr not in top_level_names(target):
                problems.append(f"{rel}:{node.lineno}: {node.value.id} has no attribute {node.attr!r}")
    bound = bound_names(tree) | set(dir(builtins)) | {"__file__", "__name__", "__doc__"}
    loaded = [n for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)]
    for name in loaded:
        if name.id not in bound:
            problems.append(f"{rel}:{name.lineno}: undefined name {name.id!r}")
    used = {n.id for n in loaded} | {
        n.value.id for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
    }
    strings = " ".join(n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str))
    exported = set()
    for node in tree.body if isinstance(tree, ast.Module) else []:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
            exported = {e.value for e in ast.walk(node.value) if isinstance(e, ast.Constant)}
    if path.name != "__init__.py":
        for name, lineno in imported.items():
            if name not in used and name not in exported and name not in strings.split():
                line = source.splitlines()[lineno - 1]
                if "noqa: F401" not in line and "noqa" not in line:
                    problems.append(f"{rel}:{lineno}: unused import {name!r}")
    return problems


def main() -> int:
    sys.path.insert(0, str(ROOT))
    files: list[Path] = []
    for target in TARGETS:
        path = ROOT / target
        files.extend(sorted(path.rglob("*.py")) if path.is_dir() else [path] if path.exists() else [])
    problems = [p for f in files for p in check_file(f)]
    for problem in problems:
        print(problem)
    print(f"{len(files)} files checked, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
