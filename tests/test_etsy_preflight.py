import json
from pathlib import Path

from planner_generator.etsy_integration.config import EtsyApiConfig
from planner_generator.etsy_integration.preflight import run_etsy_preflight


ROOT = Path(__file__).resolve().parents[1]


def test_etsy_preflight_passes_for_complete_payload(tmp_path):
    payload_path = _draft_payload_path(tmp_path)

    result = run_etsy_preflight(payload_path, tmp_path / "preflight", config=_valid_config())

    assert result.output_path.exists()
    assert result.report["ready_for_live_draft"] is True
    assert result.report["errors"] == []
    assert len(result.report["file_checks"]) == 2
    assert result.report["auto_publish"] is False


def test_etsy_preflight_accepts_generated_payload_price_without_config_price(tmp_path):
    payload_path = _draft_payload_path(tmp_path)
    config = EtsyApiConfig("api-key", "access-token", "42", "1234", "", 999, api_secret="api-secret")

    result = run_etsy_preflight(payload_path, tmp_path / "preflight", config=config)

    assert result.report["ready_for_live_draft"] is True
    assert not any("price" in error.lower() for error in result.report["errors"])


def test_etsy_preflight_reports_missing_config_and_files(tmp_path):
    payload_path = _draft_payload_path(tmp_path)
    payload = json.loads(payload_path.read_text(encoding="utf-8"))
    payload["upload_plan"]["digital_files"] = ["exports/pdf/us-letter/missing.pdf"]
    payload_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    result = run_etsy_preflight(payload_path, tmp_path / "preflight", config=EtsyApiConfig("", "", "", "", "", 0))

    assert result.report["ready_for_live_draft"] is False
    assert any("Missing Etsy configuration" in error for error in result.report["errors"])
    assert any("Missing digital_file" in error for error in result.report["errors"])


def _draft_payload_path(tmp_path: Path) -> Path:
    bundle_dir = tmp_path / "fixture"
    payload_path = bundle_dir / "listing/etsy_draft_payload.json"
    pdf_path = bundle_dir / "files/product.pdf"
    image_path = bundle_dir / "images/preview.png"
    pdf_path.parent.mkdir(parents=True)
    image_path.parent.mkdir(parents=True)
    pdf_path.write_bytes(b"%PDF-1.4\n%%EOF\n")
    image_path.write_bytes(b"\x89PNG\r\n\x1a\nfixture")
    payload_path.parent.mkdir(parents=True)
    payload_path.write_text(
        json.dumps(
            {
                "state": "draft",
                "type": "download",
                "title": "Fixture planner",
                "description": "A lightweight submission fixture.",
                "tags": ["planner fixture"],
                "price": "9.99",
                "safety": {"auto_publish": False},
                "upload_plan": {
                    "digital_files": ["files/product.pdf"],
                    "listing_images": ["images/preview.png"],
                },
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return payload_path


def _valid_config() -> EtsyApiConfig:
    return EtsyApiConfig("api-key", "access-token", "42", "1234", "9.99", 999, api_secret="api-secret")
