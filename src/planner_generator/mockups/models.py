from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Tuple


@dataclass(frozen=True)
class MockupArtifact:
    artifact_id: str
    mockup_type: str
    source_artifact_ids: Tuple[str, ...]
    canonical_source_artifact_ids: Tuple[str, ...]
    source_sha256s: Tuple[str, ...]
    canonical_page_sha256s: Tuple[str, ...]
    source_page_numbers: Tuple[int, ...]
    visible_text: Tuple[str, ...]
    output_path: Path
    output_sha256: str
    width: int
    height: int
    composition_fingerprint: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "artifact_id": self.artifact_id,
            "mockup_type": self.mockup_type,
            "source_artifact_ids": list(self.source_artifact_ids),
            "canonical_source_artifact_ids": list(self.canonical_source_artifact_ids),
            "source_sha256s": list(self.source_sha256s),
            "canonical_page_sha256s": list(self.canonical_page_sha256s),
            "source_page_numbers": list(self.source_page_numbers),
            "visible_text": list(self.visible_text),
            "output_path": str(self.output_path),
            "output_sha256": self.output_sha256,
            "width": self.width,
            "height": self.height,
            "composition_fingerprint": self.composition_fingerprint,
        }
