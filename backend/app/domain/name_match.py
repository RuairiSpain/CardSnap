"""Golfer name matching (SPEC §4.7)."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field

from app.domain.nicknames import canonical

_NON_ALPHA = re.compile(r"[^a-z ]")
_DIGITS = re.compile(r"\d+")
INITIAL_RULE_SCORE = 0.9
TOP_N = 5


def normalize(text: str) -> str:
    folded = "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch))
    cleaned = _NON_ALPHA.sub(" ", folded.lower())
    return " ".join(canonical(token) for token in cleaned.split())


def jaro(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    window = max(max(len(a), len(b)) // 2 - 1, 0)
    a_flags = [False] * len(a)
    b_flags = [False] * len(b)
    matches = 0
    for i, ch in enumerate(a):
        for j in range(max(0, i - window), min(len(b), i + window + 1)):
            if not b_flags[j] and b[j] == ch:
                a_flags[i] = b_flags[j] = True
                matches += 1
                break
    if matches == 0:
        return 0.0
    a_matched = [ch for ch, flag in zip(a, a_flags, strict=True) if flag]
    b_matched = [ch for ch, flag in zip(b, b_flags, strict=True) if flag]
    transpositions = sum(x != y for x, y in zip(a_matched, b_matched, strict=True)) / 2
    return (matches / len(a) + matches / len(b) + (matches - transpositions) / matches) / 3


def jaro_winkler(a: str, b: str, p: float = 0.1, max_prefix: int = 4) -> float:
    j = jaro(a, b)
    prefix = 0
    for x, y in zip(a[:max_prefix], b[:max_prefix], strict=False):
        if x != y:
            break
        prefix += 1
    return j + prefix * p * (1 - j)


def levenshtein(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        current = [i]
        for j, cb in enumerate(b, start=1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def lev_ratio(a: str, b: str) -> float:
    longest = max(len(a), len(b))
    return 1.0 if longest == 0 else 1 - levenshtein(a, b) / longest


def token_sort_ratio(a: str, b: str) -> float:
    return lev_ratio(" ".join(sorted(a.split())), " ".join(sorted(b.split())))


def _initial_rule(a: str, b: str) -> float:
    ta, tb = a.split(), b.split()
    if len(ta) < 2 or len(tb) < 2 or ta[-1] != tb[-1]:
        return 0.0
    fa, fb = ta[0], tb[0]
    if (len(fa) == 1 and fb.startswith(fa)) or (len(fb) == 1 and fa.startswith(fb)):
        return INITIAL_RULE_SCORE
    return 0.0


def score_normalized(a: str, b: str) -> float:
    combined = 0.4 * jaro_winkler(a, b) + 0.3 * lev_ratio(a, b) + 0.3 * token_sort_ratio(a, b)
    return max(combined, _initial_rule(a, b))


def score(a: str, b: str) -> float:
    return score_normalized(normalize(a), normalize(b))


@dataclass(frozen=True)
class GolferEntry:
    golfer_id: str
    display_name: str
    aliases: tuple[str, ...] = ()
    membership_number: str | None = None
    handicap_index: object = None
    normalized_names: tuple[str, ...] = field(default=())


@dataclass(frozen=True)
class Candidate:
    golfer_id: str
    display_name: str
    score: float
    membership_number: str | None = None
    handicap_index: object = None


def golfer_score(name: str, golfer: GolferEntry) -> float:
    norm = normalize(name)
    alias_norms = [normalize(alias) for alias in golfer.aliases]
    if norm and norm in alias_norms:
        return 1.0
    digits = "".join(_DIGITS.findall(name))
    if digits and golfer.membership_number and digits == golfer.membership_number.strip():
        return 1.0
    names = [normalize(golfer.display_name), *alias_norms, *golfer.normalized_names]
    return max(score_normalized(norm, candidate) for candidate in names)


def match(name: str, golfers: Sequence[GolferEntry], limit: int = TOP_N) -> list[Candidate]:
    """Top candidates sorted by score desc, then display name."""
    if not name.strip():
        return []
    scored = [
        Candidate(g.golfer_id, g.display_name, round(golfer_score(name, g), 3), g.membership_number, g.handicap_index)
        for g in golfers
    ]
    scored.sort(key=lambda c: (-c.score, c.display_name.lower(), c.golfer_id))
    return scored[:limit]


def auto_link(candidates: Sequence[Candidate], threshold: float = 0.92, margin: float = 0.05) -> Candidate | None:
    """Best candidate if score >= threshold with margin over the second, or exactly 1.0."""
    if not candidates:
        return None
    best = candidates[0]
    second = candidates[1].score if len(candidates) > 1 else 0.0
    if best.score >= 1.0 or (best.score >= threshold and best.score - second >= margin):
        return best
    return None
