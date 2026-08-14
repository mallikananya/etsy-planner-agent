from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Tuple


@dataclass(frozen=True)
class DemonstrationArtifact:
    demonstration_id: str
    artifact_id: str
    source_artifact_id: str
    source_page_id: str
    source_page_number: int
    source_sha256: str
    template_id: str
    format_id: str
    overlay_sections: Tuple[str, ...]
    visible_text: Tuple[str, ...]
    output_path: Path
    output_sha256: str
    width: int
    height: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "demonstration_id": self.demonstration_id,
            "artifact_id": self.artifact_id,
            "source_artifact_id": self.source_artifact_id,
            "source_page_id": self.source_page_id,
            "source_page_number": self.source_page_number,
            "source_sha256": self.source_sha256,
            "template_id": self.template_id,
            "format_id": self.format_id,
            "overlay_sections": list(self.overlay_sections),
            "visible_text": list(self.visible_text),
            "output_path": str(self.output_path),
            "output_sha256": self.output_sha256,
            "width": self.width,
            "height": self.height,
        }
