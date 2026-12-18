"""Run tests/domain without pytest and measure line coverage of app/domain with the stdlib `trace` module.

Usage: python tools/run_domain_tests.py [--fail-under 100]
"""

from __future__ import annotations

import argparse
import importlib
import sys
import trace
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOMAIN_DIR = ROOT / "app" / "domain"
TESTS_DIR = ROOT / "tests" / "domain"


def _executable_lines(path: Path) -> set[int]:
    finder = getattr(trace, "_find_executable_linenos")  # noqa: B009 - stdlib helper without public alias
    return set(finder(str(path))) - {0}  # line 0 is the module RESUME pseudo-line


def run_tests(extra: list[str] | None = None) -> tuple[int, list[str]]:
    passed = 0
    failures: list[str] = []
    modules = [f"tests.domain.{f.stem}" for f in sorted(TESTS_DIR.glob("test_*.py"))]
    modules += [".".join(Path(e).with_suffix("").parts) for e in extra or []]
    for module_name in modules:
        module = importlib.import_module(module_name)
        test_file = Path(module_name.replace(".", "/"))
        for name in sorted(vars(module)):
            func = getattr(module, name)
            if not name.startswith("test_") or not callable(func):
                continue
            try:
                func()
            except Exception:  # noqa: BLE001 - report every failure
                failures.append(f"{test_file.stem}.{name}\n{traceback.format_exc()}")
            else:
                passed += 1
    return passed, failures


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fail-under", type=float, default=100.0)
    parser.add_argument("--extra", nargs="*", default=[], help="additional stdlib-only test modules (paths)")
    parser.add_argument("--cover", nargs="*", default=[], help="additional source files to report (informational)")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    for name in [m for m in sys.modules if m == "app" or m.startswith(("app.", "tests."))]:
        del sys.modules[name]
    tracer = trace.Trace(count=1, trace=0, ignoredirs=[sys.prefix, sys.exec_prefix])
    passed, failures = tracer.runfunc(run_tests, args.extra)
    counts = tracer.results().counts
    executed: dict[str, set[int]] = {}
    for (filename, lineno), _count in counts.items():
        executed.setdefault(str(Path(filename).resolve()), set()).add(lineno)

    total_lines = 0
    total_hit = 0
    print(f"{'file':<38} {'lines':>6} {'miss':>6} {'cover':>7}  missing")
    for path in [*sorted(DOMAIN_DIR.glob("*.py")), *(ROOT / c for c in args.cover)]:
        lines = _executable_lines(path)
        hit = executed.get(str(path.resolve()), set()) & lines
        missing = sorted(lines - hit)
        total_lines += len(lines)
        total_hit += len(hit)
        pct = 100.0 * len(hit) / len(lines) if lines else 100.0
        print(f"{str(path.relative_to(ROOT / 'app')):<38} {len(lines):>6} {len(missing):>6} {pct:>6.1f}%  {','.join(map(str, missing))}")
    total_pct = 100.0 * total_hit / total_lines if total_lines else 100.0
    print(f"{'TOTAL':<38} {total_lines:>6} {total_lines - total_hit:>6} {total_pct:>6.1f}%")
    for failure in failures:
        print("FAILED", failure)
    print(f"\n{passed} passed, {len(failures)} failed")
    if failures or total_pct < args.fail_under:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
