from __future__ import annotations

from dataclasses import replace
import hashlib
from pathlib import Path
import struct

import pytest

from planner_generator.assets.acquisition import AssetAcquisitionService
from planner_generator.assets.licensing import validate_png_bytes
from planner_generator.assets.models import (
    AIAssetProvenance,
    AssetDecision,
    AssetSourceType,
    UsageScope,
)
from planner_generator.assets.policy import AssetGateError
from planner_generator.assets.registry import (
    AssetRegistry,
    load_asset_registry,
    validate_asset_registry,
    write_asset_registry,
)
from planner_generator.cli.main import main
from .helpers import CONTENT, CONTENT_SHA256, approved_code_record


def test_registry_is_immutable_sorted_and_data_driven(tmp_path: Path) -> None:
    first = approved_code_record(asset_id="z-asset", relative_path="approved/z.png")
    second = approved_code_record(asset_id="a-asset", relative_path="approved/a.png")
    registry = AssetRegistry().register(first).register(second)

    assert registry.asset_ids == ("a-asset", "z-asset")
    assert AssetRegistry.from_dict(registry.to_dict()) == registry
    path = write_asset_registry(registry, tmp_path / "asset-registry.json")
    assert load_asset_registry(path) == registry
    assert AssetRegistry().asset_ids == ()


def test_every_approved_registry_record_has_source_and_license_evidence() -> None:
    with pytest.raises(ValueError, match="evidence|source"):
        approved_code_record(license_evidence=None)


def test_registry_rejects_duplicate_asset_ids() -> None:
    registry = AssetRegistry().register(approved_code_record())

    with pytest.raises(ValueError, match="Duplicate"):
        registry.register(approved_code_record())


def test_registry_scope_gate_blocks_marketing_only_from_customer_zip() -> None:
    record = replace(
        approved_code_record(),
        permitted_scopes=(UsageScope.MARKETING_ONLY,),
        decision=AssetDecision.APPROVED,
    )
    registry = AssetRegistry().register(record)

    with pytest.raises(AssetGateError, match="customer_file_redistributed"):
        registry.require_approved(record.asset_id, UsageScope.CUSTOMER_FILE_REDISTRIBUTED)


def test_registry_collects_attribution_requirements() -> None:
    record = approved_code_record(
        license_id="CC-BY-4.0",
        license_evidence=replace(
            approved_code_record().license_evidence,
            attribution_required=True,
            attribution_text="Art by Example — CC BY 4.0",
        ),
    )
    registry = AssetRegistry().register(record)

    assert registry.attribution_notices((record.asset_id,), UsageScope.PRODUCT_EMBEDDED) == (
        "Art by Example — CC BY 4.0",
    )


def test_acquisition_hashes_and_atomically_stores_only_exact_candidate_bytes(tmp_path: Path) -> None:
    record = approved_code_record()
    acquired = AssetAcquisitionService(tmp_path).acquire(record, CONTENT)

    assert acquired.record.content_sha256 == record.content_sha256
    assert acquired.path.read_bytes() == CONTENT
    assert acquired.path == tmp_path / record.relative_path

    with pytest.raises(ValueError, match="hash|size"):
        AssetAcquisitionService(tmp_path).acquire(record, CONTENT + b"changed")


def test_acquisition_rejects_symlinked_registry_destinations(tmp_path: Path) -> None:
    external = tmp_path / "external"
    external.mkdir()
    (tmp_path / "approved").symlink_to(external, target_is_directory=True)

    with pytest.raises(ValueError, match="symlink"):
        AssetAcquisitionService(tmp_path).acquire(approved_code_record(), CONTENT)
    assert list(external.iterdir()) == []


def test_acquisition_rejects_media_type_mismatch_and_oversized_dimensions(
    tmp_path: Path,
) -> None:
    mismatched = replace(approved_code_record(), media_type="image/jpeg")
    with pytest.raises(ValueError, match="image/png"):
        AssetAcquisitionService(tmp_path).acquire(mismatched, CONTENT)

    oversized = bytearray(CONTENT)
    oversized[16:24] = struct.pack(">II", 9000, 1)
    oversized_bytes = bytes(oversized)
    record = replace(
        approved_code_record(),
        content_sha256=hashlib.sha256(oversized_bytes).hexdigest(),
        size_bytes=len(oversized_bytes),
    )
    with pytest.raises(ValueError, match="dimensions"):
        AssetAcquisitionService(tmp_path).acquire(record, oversized_bytes)


def test_file_hash_mismatch_is_quarantined_by_scope_gate(tmp_path: Path) -> None:
    record = approved_code_record()
    path = tmp_path / record.relative_path
    path.parent.mkdir(parents=True)
    path.write_bytes(CONTENT + b"tampered")
    registry = AssetRegistry().register(record)

    with pytest.raises(AssetGateError, match="hash|quarantined"):
        registry.require_approved(record.asset_id, UsageScope.PRODUCT_EMBEDDED, file_path=path)


def test_png_validation_rejects_nonbytes_missing_chunks_and_zero_dimensions() -> None:
    with pytest.raises(TypeError, match="bytes"):
        validate_png_bytes("not-bytes")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="valid PNG"):
        validate_png_bytes(b"short")

    missing_header = bytearray(CONTENT)
    missing_header[12:16] = b"NOPE"
    with pytest.raises(ValueError, match="IHDR"):
        validate_png_bytes(bytes(missing_header))

    zero_width = bytearray(CONTENT)
    zero_width[16:24] = struct.pack(">II", 0, 1)
    with pytest.raises(ValueError, match="positive"):
        validate_png_bytes(bytes(zero_width))

    with pytest.raises(ValueError, match="IEND"):
        validate_png_bytes(CONTENT[:-12] + b"x" * 12)


def test_acquisition_boundary_rejects_wrong_types_size_scope_and_decision(
    tmp_path: Path,
) -> None:
    service = AssetAcquisitionService(tmp_path)
    with pytest.raises(TypeError, match="AssetRecord"):
        service.acquire(object(), CONTENT)  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="bytes"):
        service.acquire(approved_code_record(), "png")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="maximum"):
        service.acquire(approved_code_record(), b"x" * (25 * 1024 * 1024 + 1))
    with pytest.raises(ValueError, match="usage scope"):
        service.acquire(
            replace(approved_code_record(), permitted_scopes=()), CONTENT
        )
    with pytest.raises(ValueError, match="not approved"):
        service.acquire(
            replace(
                approved_code_record(),
                decision=AssetDecision.REJECTED,
                decision_reasons=("manual rejection",),
            ),
            CONTENT,
        )


def test_registry_boundary_errors_and_missing_asset_are_explicit(tmp_path: Path) -> None:
    with pytest.raises(TypeError, match="records"):
        AssetRegistry((object(),))  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="AssetRecord"):
        AssetRegistry().register(object())  # type: ignore[arg-type]
    with pytest.raises(AssetGateError, match="not registered"):
        AssetRegistry().require_approved("missing", UsageScope.PRODUCT_EMBEDDED)
    with pytest.raises(TypeError, match="mapping"):
        AssetRegistry.from_dict([])  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="schema_version"):
        AssetRegistry.from_dict({"schema_version": "1.0", "assets": [], "extra": True})
    with pytest.raises(ValueError, match="Unsupported"):
        AssetRegistry.from_dict({"schema_version": "2.0", "assets": []})
    with pytest.raises(TypeError, match="array"):
        AssetRegistry.from_dict({"schema_version": "1.0", "assets": {}})

    invalid = tmp_path / "invalid.json"
    invalid.write_text("not-json", encoding="utf-8")
    with pytest.raises(ValueError, match="valid"):
        load_asset_registry(invalid)
    with pytest.raises(FileNotFoundError):
        load_asset_registry(tmp_path / "missing.json")


def test_cli_registry_validation_runs_reject_by_default_policy(
    tmp_path: Path,
) -> None:
    invalid = AssetRegistry(
        (replace(approved_code_record(), license_id="unknown-license"),)
    )
    path = write_asset_registry(invalid, tmp_path / "registry.json")

    with pytest.raises(ValueError, match="policy returns REJECTED"):
        main(["validate-asset-registry", "--registry", str(path)])

    with pytest.raises(ValueError, match="usage scope"):
        validate_asset_registry(
            AssetRegistry((replace(approved_code_record(), permitted_scopes=()),))
        )


def test_registry_validation_cannot_approve_unreviewed_ai_output() -> None:
    provenance = AIAssetProvenance(
        provider="fixture-provider",
        model="fixture-model",
        prompt_sha256="c" * 64,
        generated_on="2026-08-03",
        output_sha256=CONTENT_SHA256,
        allowed_usage=(UsageScope.PRODUCT_EMBEDDED,),
    )
    record = approved_code_record(
        source_type=AssetSourceType.AI_GENERATED,
        source_url="generated://ai/fixture-provider/fixture-model",
        permitted_scopes=(UsageScope.PRODUCT_EMBEDDED,),
        ai_provenance=provenance,
        code_provenance=None,
    )

    with pytest.raises(ValueError, match="policy returns NEEDS_REVIEW"):
        validate_asset_registry(AssetRegistry((record,)))
