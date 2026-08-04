from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

from planner_generator.content_profiles.models import ContentProfile
from planner_generator.product_families.registry import (
    MAX_CONFIG_FILES,
    _reject_symlink_components,
    load_bounded_json_object,
)


@dataclass(frozen=True)
class ContentProfileRegistry:
    profiles: Tuple[ContentProfile, ...]

    def __post_init__(self) -> None:
        profiles = tuple(self.profiles)
        if any(not isinstance(item, ContentProfile) for item in profiles):
            raise TypeError("Content profile registry contains a non-profile value.")
        identifiers = [item.niche_id for item in profiles]
        if len(set(identifiers)) != len(identifiers):
            duplicates = sorted(item for item in set(identifiers) if identifiers.count(item) > 1)
            raise ValueError("Duplicate niche_id: {}.".format(", ".join(duplicates)))
        object.__setattr__(self, "profiles", tuple(sorted(profiles, key=lambda item: item.niche_id)))

    @property
    def niche_ids(self) -> Tuple[str, ...]:
        return tuple(item.niche_id for item in self.profiles)

    def get(self, niche_id: str) -> Optional[ContentProfile]:
        return next((item for item in self.profiles if item.niche_id == niche_id), None)

    def require(self, niche_id: str) -> ContentProfile:
        result = self.get(niche_id)
        if result is None:
            raise KeyError("Unknown content profile '{}'.".format(niche_id))
        return result


def load_content_profile_registry(directory: str | Path) -> ContentProfileRegistry:
    root = Path(directory)
    _reject_symlink_components(root)
    if not root.is_dir():
        raise FileNotFoundError(root)
    paths = tuple(sorted(root.glob("*.json"), key=lambda item: item.name))
    if not paths:
        raise ValueError("Content profile registry directory contains no JSON files.")
    if len(paths) > MAX_CONFIG_FILES:
        raise ValueError("Content profile registry exceeds the file-count limit.")
    profiles = []
    for path in paths:
        profile = ContentProfile.from_dict(load_bounded_json_object(path))
        if path.stem != profile.niche_id:
            raise ValueError(
                "Content profile filename '{}' must match niche_id '{}'.".format(
                    path.stem, profile.niche_id
                )
            )
        profiles.append(profile)
    return ContentProfileRegistry(tuple(profiles))


__all__ = ("ContentProfileRegistry", "load_content_profile_registry")
