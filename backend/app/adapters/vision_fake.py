"""Fake vision reader: `<image path>.truth.json` verbatim, else deterministic values from sha256(image)."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence

from app.adapters.sidecars import vision_from_dict
from app.services.ports import BlobStore, VisionHole, VisionPlayer, VisionResult

DEFAULT_NAMES: tuple[str, ...] = ("John Smith", "Ana López", "Peter Brown", "Mary Jones")


class FakeVisionReader:
    def __init__(self, blobs: BlobStore, names: Sequence[str] = DEFAULT_NAMES) -> None:
        self.blobs = blobs
        self.names = tuple(names)

    def read_card(
        self, image: bytes, template_summary: str, players_hint: int | None, source_path: str | None = None
    ) -> VisionResult | None:
        if source_path:
            found, _ = self.blobs.exists(f"{source_path}.truth.json")
            if found:
                return vision_from_dict(json.loads(self.blobs.get_bytes(f"{source_path}.truth.json")), model="fake")
        digest = hashlib.sha256(image).digest()
        count = players_hint or 2
        players = []
        for position in range(1, count + 1):
            holes = tuple(
                VisionHole(hole, str(3 + digest[(position * 18 + hole) % len(digest)] % 4), None) for hole in range(1, 19)
            )
            name = self.names[(digest[position] + position) % len(self.names)]
            players.append(VisionPlayer(position=position, name=name, handicap=None, holes=holes))
        return VisionResult(players=tuple(players), marker_signature_present=True, model="fake")
