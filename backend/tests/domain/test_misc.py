import ast
import sys
from pathlib import Path

from app.domain import duplicates, enums
from app.domain.duplicates import Fingerprint
from app.domain.errors import DomainError

DOMAIN = Path(__file__).resolve().parents[2] / "app" / "domain"


def test_domain_is_stdlib_only() -> None:
    allowed = set(sys.stdlib_module_names) | {"__future__"}
    for path in DOMAIN.glob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            for name in names:
                top = name.split(".")[0]
                assert top in allowed or name.startswith("app.domain"), f"{path.name} imports {name}"


def test_enums() -> None:
    assert enums.role_at_least(enums.Role.OWNER, enums.Role.ADMIN)
    assert not enums.role_at_least(enums.Role.STAFF, enums.Role.ADMIN)
    assert enums.RoundStatus is enums.PlayerStatus
    assert enums.WebhookEventType.SCAN_APPROVED == "scan.approved"
    assert enums.RETENTION_DAYS == (7, 30, 60, 90, 180, 365)
    assert len(enums.WarningCode) == 16 and len(enums.CellKind) == 15


def test_domain_error() -> None:
    err = DomainError("x_code")
    assert err.code == "x_code" and str(err) == "x_code"
    assert str(DomainError("c", "msg")) == "msg"


def test_duplicates() -> None:
    assert duplicates.hamming("ff", "0f") == 4
    target = Fingerprint("s0", "ffffffffffffffff", "abc")
    same_sha = [Fingerprint("s0", "ffffffffffffffff", "abc"), Fingerprint("s1", None, "abc")]
    assert duplicates.find_duplicate(target, same_sha, 6) == "s1"
    near = [Fingerprint("s2", "fffffffffffffff0", None), Fingerprint("s3", "ffffffffffffff00", "zzz"), Fingerprint("s4", None, None)]
    assert duplicates.find_duplicate(target, near, 6) == "s2"
    assert duplicates.find_duplicate(target, [Fingerprint("s5", "0000000000000000", None)], 6) is None
    assert duplicates.find_duplicate(Fingerprint("s0", None, None), near, 6) is None
    assert duplicates.find_duplicate(Fingerprint("s0", "fffffffffffffff0", None), [*near[:0], near[1], near[0]], 6) == "s2"
