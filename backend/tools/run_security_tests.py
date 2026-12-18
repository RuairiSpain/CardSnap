"""Run the security unit tests (tests/security plus the stdlib core/adapter suites) without pytest and enforce line
coverage of the security modules with the stdlib `trace` module (ADR-0025). Needs only the stdlib plus the declared
runtime packages PyJWT, cryptography and Pillow, so it also runs where FastAPI/SQLAlchemy are not installed.

Usage: python tools/run_security_tests.py [--fail-under 100]
"""

from __future__ import annotations

import argparse
import importlib
import sys
import trace
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEST_MODULES = [
    *sorted(f"tests.security.{p.stem}" for p in (ROOT / "tests" / "security").glob("test_*.py")),
    "tests.services.test_stdlib_core",
    "tests.adapters.test_stdlib_adapters",
]
COVERED = [
    "app/core/filenames.py",
    "app/core/image_safety.py",
    "app/core/jwks.py",
    "app/core/llm_guard.py",
    "app/core/log_redaction.py",
    "app/core/rate_limit.py",
    "app/core/runtime_guard.py",
    "app/core/secret_box.py",
    "app/core/ssrf.py",
    "app/core/webhook_signing.py",
    "app/adapters/auth_entra.py",
]


def _executable_lines(path: Path) -> set[int]:
    finder = getattr(trace, "_find_executable_linenos")  # noqa: B009 - stdlib helper without public alias
    return set(finder(str(path))) - {0}


def run_tests() -> tuple[int, list[str]]:
    passed, failures = 0, []
    for module_name in TEST_MODULES:
        module = importlib.import_module(module_name)
        for name in sorted(vars(module)):
            func = getattr(module, name)
            if not name.startswith("test_") or not callable(func):
                continue
            try:
                func()
            except Exception:  # noqa: BLE001 - report every failure
                failures.append(f"{module_name}.{name}\n{traceback.format_exc()}")
            else:
                passed += 1
    return passed, failures


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fail-under", type=float, default=100.0)
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    tracer = trace.Trace(count=1, trace=0, ignoredirs=[sys.prefix, sys.exec_prefix])
    passed, failures = tracer.runfunc(run_tests)
    executed: dict[str, set[int]] = {}
    for (filename, lineno), _count in tracer.results().counts.items():
        executed.setdefault(str(Path(filename).resolve()), set()).add(lineno)
    total = hit_total = 0
    print(f"{'file':<34} {'lines':>6} {'miss':>6} {'cover':>7}  missing")
    for rel in COVERED:
        path = ROOT / rel
        lines = _executable_lines(path)
        hit = executed.get(str(path.resolve()), set()) & lines
        missing = sorted(lines - hit)
        total += len(lines)
        hit_total += len(hit)
        pct = 100.0 * len(hit) / len(lines) if lines else 100.0
        print(f"{rel.removeprefix('app/'):<34} {len(lines):>6} {len(missing):>6} {pct:>6.1f}%  {','.join(map(str, missing))}")
    pct_total = 100.0 * hit_total / total if total else 100.0
    print(f"{'TOTAL':<34} {total:>6} {total - hit_total:>6} {pct_total:>6.1f}%")
    for failure in failures:
        print("FAILED", failure)
    print(f"\n{passed} passed, {len(failures)} failed")
    return 1 if failures or pct_total < args.fail_under else 0


if __name__ == "__main__":
    raise SystemExit(main())
