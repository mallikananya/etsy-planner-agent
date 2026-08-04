from __future__ import annotations

import copy
import json
from dataclasses import replace
from pathlib import Path

import pytest

from planner_generator.assets.models import AssetDecision, UsageScope
from planner_generator.assets.licensing import MAX_ASSET_BYTES
from planner_generator.assets.policy import AssetGateError
from planner_generator.assets.registry import AssetRegistry
from planner_generator.product_compiler import compile_product
from planner_generator.product_specification import ProductSpecification
from .helpers import CONTENT, approved_code_record


FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "product_specs" / "minimal_multiformat.json"


class RecordingCoordinator:
    def __init__(self) -> None:
        self.called = False

    def render(self, context, store):
        self.called = True
        raise RuntimeError("coordinator reached")


def _specification(usage_scope: str = "product_embedded") -> ProductSpecification:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    payload = copy.deepcopy(payload)
    payload["assets"] = [
        {
            "asset_id": "code-ornament",
            "path": "approved/code-ornament.png",
            "origin": "code_generated",
            "license": "generated",
            "usage_scope": usage_scope,
        }
    ]
    return ProductSpecification.from_dict(payload)


def test_unregistered_asset_blocks_before_renderer_or_output_side_effects(tmp_path: Path) -> None:
    coordinator = RecordingCoordinator()

    with pytest.raises(AssetGateError, match="code-ornament"):
        compile_product(_specification(), tmp_path, coordinator=coordinator, asset_registry=None)

    assert coordinator.called is False
    assert list(tmp_path.iterdir()) == []


def test_nonapproved_asset_blocks_before_renderer_or_output_side_effects(tmp_path: Path) -> None:
    coordinator = RecordingCoordinator()
    record = replace(approved_code_record(), decision=AssetDecision.NEEDS_REVIEW)

    with pytest.raises(AssetGateError, match="approved"):
        compile_product(
            _specification(),
            tmp_path,
            coordinator=coordinator,
            asset_registry=AssetRegistry().register(record),
        )

    assert coordinator.called is False
    assert list(tmp_path.iterdir()) == []


def test_scope_hash_path_and_license_bound_approval_reaches_only_canonical_coordinator(tmp_path: Path) -> None:
    coordinator = RecordingCoordinator()
    record = approved_code_record()
    registry = AssetRegistry().register(record)
    asset_root = tmp_path / "assets"
    asset_path = asset_root / record.relative_path
    asset_path.parent.mkdir(parents=True)
    asset_path.write_bytes(CONTENT)

    with pytest.raises(RuntimeError, match="coordinator reached"):
        compile_product(
            _specification(),
            tmp_path / "output",
            coordinator=coordinator,
            asset_registry=registry,
            asset_root=asset_root,
        )

    assert coordinator.called is True
    registry.require_approved("code-ornament", UsageScope.PRODUCT_EMBEDDED)


@pytest.mark.parametrize("write_bytes", [None, CONTENT + b"tampered"])
def test_missing_or_changed_registered_bytes_block_before_rendering(
    tmp_path: Path, write_bytes: bytes | None
) -> None:
    coordinator = RecordingCoordinator()
    record = approved_code_record()
    registry = AssetRegistry().register(record)
    asset_root = tmp_path / "assets"
    if write_bytes is not None:
        asset_path = asset_root / record.relative_path
        asset_path.parent.mkdir(parents=True)
        asset_path.write_bytes(write_bytes)

    with pytest.raises(AssetGateError, match="file|hash|missing|root"):
        compile_product(
            _specification(),
            tmp_path / "output",
            coordinator=coordinator,
            asset_registry=registry,
            asset_root=asset_root,
        )

    assert coordinator.called is False
    assert not (tmp_path / "output").exists()


def test_oversized_registered_file_blocks_before_full_png_validation_or_rendering(
    tmp_path: Path,
) -> None:
    coordinator = RecordingCoordinator()
    record = approved_code_record()
    registry = AssetRegistry().register(record)
    asset_root = tmp_path / "assets"
    asset_path = asset_root / record.relative_path
    asset_path.parent.mkdir(parents=True)
    with asset_path.open("wb") as handle:
        handle.truncate(MAX_ASSET_BYTES + 1)

    with pytest.raises(AssetGateError, match="maximum allowed byte size"):
        compile_product(
            _specification(),
            tmp_path / "output",
            coordinator=coordinator,
            asset_registry=registry,
            asset_root=asset_root,
        )

    assert coordinator.called is False
    assert not (tmp_path / "output").exists()


@pytest.mark.parametrize("scope", [UsageScope.MARKETING_ONLY, UsageScope.SOURCE_ONLY])
def test_non_product_scopes_never_reach_the_canonical_product_renderer(
    tmp_path: Path, scope: UsageScope
) -> None:
    coordinator = RecordingCoordinator()
    registry = AssetRegistry().register(
        replace(approved_code_record(), permitted_scopes=(scope,))
    )

    with pytest.raises(AssetGateError, match="product_embedded"):
        compile_product(
            _specification(scope.value),
            tmp_path,
            coordinator=coordinator,
            asset_registry=registry,
        )

    assert coordinator.called is False
    assert list(tmp_path.iterdir()) == []
