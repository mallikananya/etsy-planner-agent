from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

from planner_generator.artifacts.paths import ProductRunPaths
from planner_generator.assets.models import UsageScope
from planner_generator.assets.registry import (
    load_asset_registry,
    validate_asset_registry,
)
from planner_generator.campaign.loader import load_verified_product_manifest
from planner_generator.campaign.pipeline import build_listing_package
from planner_generator.content_profiles.registry import load_content_profile_registry
from planner_generator.content_profiles.resolution import resolve_content_profile
from planner_generator.creative_system.design_profiles import load_design_profile_registry
from planner_generator.creative_system.brand_policy import BrandPolicy
from planner_generator.format_adapters.base import load_format_adapter_registry
from planner_generator.opportunities.selection import select_opportunities
from planner_generator.orchestration.foundation_runner import (
    FoundationFixtureRunner,
    resolve_repository_manifest,
)
from planner_generator.orchestration.models import JobState
from planner_generator.orchestration.paths import OrchestrationRunPaths
from planner_generator.orchestration.queue import (
    load_job_history,
    load_json_object,
    load_opportunity_queue,
    write_job_history,
)
from planner_generator.orchestration.scheduler import DailyProductionPolicy, ProductionScheduler
from planner_generator.publishing.etsy.capabilities import load_capability_snapshot
from planner_generator.publishing.etsy.client import EtsyApiClient, EtsyApiConfig, UrllibEtsyTransport
from planner_generator.publishing.etsy.operations import OperationJournal
from planner_generator.publishing.etsy.payload import create_draft_payload
from planner_generator.publishing.etsy.publishing import publish_approved
from planner_generator.publishing.etsy.simulation import SimulatedEtsyClient
from planner_generator.publishing.etsy.submission import (
    EtsyDraftReceipt,
    EtsyDraftSubmissionService,
    SubmissionRetryPolicy,
)
from planner_generator.publishing.etsy.verification import RemoteVerificationReport
from planner_generator.product_compiler import compile_product
from planner_generator.product_design.samples import render_candidate_samples
from planner_generator.product_design.selection import resolve_product_design
from planner_generator.product_families.registry import load_product_family_registry
from planner_generator.product_specification.loader import load_product_specification
from planner_generator.product_specification.models import SpecPurpose
from planner_generator.reference_corpus import (
    load_reference_corpus,
    validate_reference_corpus,
)
from planner_generator.reference_corpus.analysis.patterns import synthesize_patterns
from planner_generator.reference_corpus.ingestion import ReferenceIngestionService
from planner_generator.reference_corpus.ingestion.retrieval import PinnedHttpsRetriever
from planner_generator.reference_corpus.ingestion.snapshots import SnapshotRetriever
from planner_generator.reference_corpus.registry import (
    ReferenceRegistry,
    load_reference_registry,
    validate_generated_reference_documents,
    write_reference_documents,
    write_reference_registry,
)
from planner_generator.reference_corpus.pattern_index import load_reference_pattern_index
from planner_generator.release.approvals import (
    EtsyDraftApproval,
    approve_draft,
    reject_draft,
    request_revision,
)
from planner_generator.release.loader import load_release_candidate
from planner_generator.release.validation import validate_release_candidate
from planner_generator.review.etsy_draft_review import write_etsy_draft_review
from planner_generator.final_review.decisions import ReviewDecision, record_review_decision
from planner_generator.final_review.release_summary import ReleaseReviewPackage
from planner_generator.templates.compatibility import (
    CompatibilityRequest,
    evaluate_compatibility,
)
from planner_generator.templates.registry import load_template_registry


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="planner-generator",
        description="Validate canonical truth and run bounded local product-studio workflows.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser(
        "validate-product-spec",
        help="Validate a canonical ProductSpecification without writing artifacts.",
    )
    validate_parser.add_argument("--spec", required=True, help="ProductSpecification JSON path.")

    render_parser = subparsers.add_parser(
        "render-foundation-fixture",
        help="Render only the two-page Phase 1 smoke fixture through the canonical compiler.",
    )
    render_parser.add_argument("--spec", required=True, help="Foundation ProductSpecification JSON path.")
    render_parser.add_argument("--output", required=True, help="Output root for the isolated revision/run.")
    render_parser.add_argument("--run-id", default=None, help="Optional deterministic run identifier.")

    reference_validate = subparsers.add_parser(
        "validate-reference-corpus",
        help="Validate a data-driven reference source registry without retrieving it.",
    )
    reference_validate.add_argument("--sources", required=True)

    reference_build = subparsers.add_parser(
        "build-reference-intelligence",
        help="Ingest references and generate the structured registry and corpus documents.",
    )
    reference_build.add_argument("--sources", required=True)
    reference_build.add_argument("--snapshot-map")
    reference_build.add_argument("--snapshot-root")
    reference_build.add_argument(
        "--live",
        action="store_true",
        help="Retrieve configured public HTTPS pages using the pinned safe retriever.",
    )
    reference_build.add_argument("--retrieved-on", required=True)
    reference_build.add_argument("--output", required=True)
    reference_build.add_argument(
        "--registry-output",
        help="Optional exact registry JSON destination (defaults under --output).",
    )
    reference_build.add_argument(
        "--docs-output",
        help="Optional exact generated-docs directory (defaults under --output).",
    )

    asset_validate = subparsers.add_parser(
        "validate-asset-registry",
        help="Validate the closed, reject-by-default Phase 2 asset registry.",
    )
    asset_validate.add_argument("--registry", required=True)

    platform_validate = subparsers.add_parser(
        "validate-design-platform",
        help="Validate all Phase 3 registries, coverage, and exact approved assets.",
    )
    _add_design_platform_arguments(platform_validate)

    sample_render = subparsers.add_parser(
        "render-design-samples",
        help="Resolve and render bounded Phase 3 candidate samples; no full product is generated.",
    )
    sample_render.add_argument("--spec", required=True)
    sample_render.add_argument("--output", required=True)
    sample_render.add_argument("--run-id", default="phase3-sample")
    _add_design_platform_arguments(sample_render)

    marketing_validate = subparsers.add_parser(
        "validate-marketing-input",
        help="Validate an exact PASS-bound Phase 5 verified-product manifest.",
    )
    marketing_validate.add_argument("--manifest", required=True)

    marketing_build = subparsers.add_parser(
        "build-listing-package",
        help="Build a local verified listing package without publishing or generating a customer product.",
    )
    marketing_build.add_argument("--manifest", required=True)
    marketing_build.add_argument("--output", required=True)
    marketing_build.add_argument("--run-id", default="phase5-smoke")
    marketing_build.add_argument("--asset-registry")
    marketing_build.add_argument("--asset-root")
    marketing_build.add_argument("--retry-budget", type=int, default=2)

    orchestration_validate = subparsers.add_parser(
        "validate-orchestration-config",
        help="Validate the closed Phase 6 daily policy and opportunity queue.",
    )
    orchestration_validate.add_argument("--policy", required=True)
    orchestration_validate.add_argument("--opportunities", required=True)

    orchestration_run = subparsers.add_parser(
        "run-orchestration-batch",
        help="Run a bounded local multi-job fixture batch without product or Etsy publication.",
    )
    orchestration_run.add_argument("--policy", required=True)
    orchestration_run.add_argument("--opportunities", required=True)
    orchestration_run.add_argument("--output", required=True)
    orchestration_run.add_argument("--batch-id", required=True)
    orchestration_run.add_argument("--resume", action="store_true")

    revision_run = subparsers.add_parser(
        "run-orchestration-revision",
        help="Run one explicitly addressed immutable revision job without latest-job discovery.",
    )
    revision_run.add_argument("--policy", required=True)
    revision_run.add_argument("--opportunities", required=True)
    revision_run.add_argument("--history", required=True)
    revision_run.add_argument("--parent-history", required=True)
    revision_run.add_argument("--output", required=True)

    review_decision = subparsers.add_parser(
        "record-final-review-decision",
        help="Record an immutable approve, reject, or request-revision decision.",
    )
    review_decision.add_argument("--history", required=True)
    review_decision.add_argument("--package", required=True)
    review_decision.add_argument(
        "--decision",
        required=True,
        choices=("approve", "reject", "request-revision"),
    )
    review_decision.add_argument("--reason", required=True)
    review_decision.add_argument("--output", required=True)
    review_decision.add_argument("--timestamp", required=True)

    release_validate = subparsers.add_parser(
        "validate-release-candidate",
        help="Verify an immutable release manifest and every exact uploadable artifact.",
    )
    release_validate.add_argument("--release", required=True)
    release_validate.add_argument("--artifact-root", required=True)
    release_validate.add_argument("--output", required=True)

    release_simulate = subparsers.add_parser(
        "simulate-etsy-release",
        help="Run a deterministic local Etsy draft simulation without network access or publication.",
    )
    release_simulate.add_argument("--release", required=True)
    release_simulate.add_argument("--artifact-root", required=True)
    release_simulate.add_argument("--output", required=True)

    etsy = subparsers.add_parser(
        "etsy",
        help="Explicit, approval-gated Etsy remote actions.",
    )
    etsy_actions = etsy.add_subparsers(dest="etsy_action", required=True)
    create_draft = etsy_actions.add_parser("create-draft", help="Create or resume one Etsy draft.")
    create_draft.add_argument("--release", required=True)
    create_draft.add_argument("--artifact-root", required=True)
    create_draft.add_argument("--capabilities", required=True)
    create_draft.add_argument("--output", required=True)
    create_draft.add_argument("--confirm-create-draft", action="store_true")

    approve = etsy_actions.add_parser("approve", help="Approve one exact verified Etsy draft state.")
    approve.add_argument("--release", required=True)
    approve.add_argument("--draft-receipt", required=True)
    approve.add_argument("--operator", required=True)
    approve.add_argument("--timestamp", required=True)
    approve.add_argument("--output", required=True)

    for action_name in ("reject", "request-revision"):
        decision_parser = etsy_actions.add_parser(
            action_name,
            help="Record a hash-bound Etsy draft {} decision.".format(action_name),
        )
        decision_parser.add_argument("--release", required=True)
        decision_parser.add_argument("--draft-receipt", required=True)
        decision_parser.add_argument("--operator", required=True)
        decision_parser.add_argument("--reason", required=True)
        decision_parser.add_argument("--timestamp", required=True)
        decision_parser.add_argument("--output", required=True)

    publish = etsy_actions.add_parser("publish", help="Explicitly publish one currently approved Etsy draft.")
    publish.add_argument("--release", required=True)
    publish.add_argument("--artifact-root", required=True)
    publish.add_argument("--draft-receipt", required=True)
    publish.add_argument("--approval", required=True)
    publish.add_argument("--capabilities", required=True)
    publish.add_argument("--output", required=True)
    publish.add_argument("--confirm-live", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)

    if args.command == "validate-release-candidate":
        candidate = load_release_candidate(Path(args.release))
        report = validate_release_candidate(candidate, Path(args.artifact_root))
        _write_json_destination(Path(args.output), report.to_dict())
        print("Release candidate valid: {} ({} exact artifacts).".format(
            candidate.release_id, len(report.verified_artifact_ids)
        ))
        return

    if args.command == "simulate-etsy-release":
        candidate = load_release_candidate(Path(args.release))
        output = Path(args.output)
        output.mkdir(parents=True, exist_ok=True)
        preflight = validate_release_candidate(candidate, Path(args.artifact_root))
        _write_json_destination(output / "etsy-preflight-report.json", preflight.to_dict())
        _write_json_destination(output / "etsy-draft-payload.json", create_draft_payload(candidate))
        receipt = EtsyDraftSubmissionService(
            client=SimulatedEtsyClient(candidate),
            journal=OperationJournal(output / "etsy-operation-journal.json"),
            retry_policy=SubmissionRetryPolicy(max_attempts_per_invocation=2, backoff_seconds=(0, 0)),
            sleep=lambda _: None,
        ).submit(candidate, Path(args.artifact_root))
        receipt_path = _write_json_destination(output / "etsy-draft-receipt.json", receipt.to_dict())
        _write_remote_verification(output, receipt)
        review_path = write_etsy_draft_review(candidate, receipt, output / "etsy-draft-review.html")
        print("Phase 7 mock Etsy draft verified; no network request or publication occurred.")
        print("Etsy draft receipt: {}".format(receipt_path))
        print("Compact draft review: {}".format(review_path))
        return

    if args.command == "etsy":
        _run_etsy_command(args)
        return

    if args.command == "validate-reference-corpus":
        corpus = load_reference_corpus(Path(args.sources))
        validate_reference_corpus(corpus)
        print("Reference corpus valid: {} sources.".format(len(corpus.sources)))
        return

    if args.command == "validate-asset-registry":
        registry = load_asset_registry(Path(args.registry))
        validate_asset_registry(registry)
        print("Asset registry valid: {} registered assets.".format(len(registry.records)))
        return

    if args.command == "validate-design-platform":
        platform = _load_design_platform(args)
        counts = _validate_design_platform(platform)
        print(
            "Design platform valid: {} product families, {} content profiles, "
            "{} design profiles, {} production templates, and {} format adapters.".format(
                counts[0], counts[1], counts[2], counts[3], counts[4]
            )
        )
        return

    if args.command == "validate-marketing-input":
        manifest = load_verified_product_manifest(Path(args.manifest))
        print(
            "Marketing input valid: {} revision {} with {} exact page artifact(s) and {} verified claim(s).".format(
                manifest.product_id,
                manifest.revision,
                len(manifest.pages),
                len(manifest.claims),
            )
        )
        return

    if args.command == "build-listing-package":
        result = build_listing_package(
            manifest_path=Path(args.manifest),
            output_root=Path(args.output),
            run_id=args.run_id,
            asset_registry_path=Path(args.asset_registry) if args.asset_registry else None,
            asset_root=Path(args.asset_root) if args.asset_root else None,
            retry_budget=args.retry_budget,
        )
        print("Verified Phase 5 listing package built locally; no product or Etsy draft was generated.")
        print("Listing package manifest: {}".format(result.package_manifest_path))
        print("Mockup contact sheet: {}".format(result.mockup_contact_sheet_path))
        print("Carousel contact sheet: {}".format(result.carousel_contact_sheet_path))
        print("Showroom: {}".format(result.showroom_path))
        return

    if args.command in {
        "validate-orchestration-config",
        "run-orchestration-batch",
        "run-orchestration-revision",
    }:
        policy = DailyProductionPolicy.from_dict(load_json_object(Path(args.policy)))
        queue = load_opportunity_queue(Path(args.opportunities))
        selection = select_opportunities(queue.candidates, policy.scoring)
        for item in selection.selected:
            manifest_path = resolve_repository_manifest(
                REPOSITORY_ROOT,
                item.candidate.verified_manifest_path,
            )
            manifest = load_verified_product_manifest(manifest_path)
            if manifest.product_id != item.candidate.product_id:
                raise ValueError(
                    "Selected opportunity '{}' does not match its verified manifest identity.".format(
                        item.candidate.candidate_id
                    )
                )
        if args.command == "validate-orchestration-config":
            print(
                "Orchestration configuration valid: {} opportunities, {} selected, and {} rejected by policy.".format(
                    len(queue.candidates), len(selection.selected), len(selection.rejected)
                )
            )
            return
        if args.command == "run-orchestration-revision":
            job = load_job_history(Path(args.history))
            revision_item = next(
                (
                    item
                    for item in (*selection.selected, *selection.rejected)
                    if item.candidate.candidate_id == job.candidate_id
                    and item.candidate.product_id == job.product_id
                ),
                None,
            )
            if revision_item is None:
                raise ValueError("Revision history does not match an explicit opportunity queue entry.")
            if not revision_item.score_report.eligible:
                raise ValueError("Revision opportunity no longer passes configured eligibility gates.")
            candidate = revision_item.candidate
            result, _ = ProductionScheduler(
                policy=policy,
                runner=FoundationFixtureRunner(REPOSITORY_ROOT),
            ).run_revision_job(
                candidate,
                history_path=Path(args.history),
                parent_history_path=Path(args.parent_history),
                output_root=Path(args.output),
            )
            print("Immutable revision job complete: {} -> {}.".format(result.job_id, result.state.value))
            print("Job history: {}".format(result.history_path))
            return
        result = ProductionScheduler(
            policy=policy,
            runner=FoundationFixtureRunner(REPOSITORY_ROOT),
        ).run_batch(
            queue.candidates,
            output_root=Path(args.output),
            batch_id=args.batch_id,
            resume=args.resume,
        )
        escalations = sum(1 for item in result.jobs if item.state is JobState.NEEDS_OPERATOR_REVIEW)
        print(
            "Phase 6 fixture batch complete: {} evaluated, {} selected, and {} genuine escalation(s); "
            "no product, customer ZIP, Etsy draft, or live listing was generated.".format(
                len(queue.candidates), len(result.jobs), escalations
            )
        )
        print("Batch manifest: {}".format(result.batch_manifest_path))
        print("Final-review inbox: {}".format(result.inbox_path))
        print("Operational metrics: {}".format(result.metrics_path))
        return

    if args.command == "record-final-review-decision":
        history_path = Path(args.history)
        job = load_job_history(history_path)
        package = ReleaseReviewPackage.from_dict(load_json_object(Path(args.package)))
        decision = {
            "approve": ReviewDecision.APPROVE,
            "reject": ReviewDecision.REJECT,
            "request-revision": ReviewDecision.REQUEST_REVISION,
        }[args.decision]
        result = record_review_decision(
            job,
            package,
            decision=decision,
            reason=args.reason,
            output_root=Path(args.output) / "review-decisions",
            timestamp=args.timestamp,
            artifact_root=history_path.parents[1],
        )
        write_job_history(history_path, result.job)
        print("Final review decision recorded: {} -> {}.".format(job.job_id, result.job.state.value))
        print("Decision record: {}".format(result.record_path))
        if result.new_revision_job is not None:
            paths = OrchestrationRunPaths(
                Path(args.output),
                result.new_revision_job.product_id,
                result.new_revision_job.revision,
                result.new_revision_job.run_id,
            )
            write_job_history(paths.history_path, result.new_revision_job)
            print("New revision job: {}".format(paths.history_path))
        return

    if args.command == "build-reference-intelligence":
        _build_reference_intelligence(args)
        return

    specification = load_product_specification(args.spec)

    if args.command == "render-design-samples":
        platform = _load_design_platform(args)
        _validate_design_platform(platform)
        paths = ProductRunPaths(
            Path(args.output),
            specification.identity.product_id,
            specification.revision,
            args.run_id,
        )
        paths.prepare_run_root()
        sample_root = paths.prepare_destination(
            "design-samples/.candidate-root"
        ).parent
        resolution = resolve_product_design(
            specification,
            family_registry=platform[0],
            content_registry=platform[1],
            design_registry=platform[2],
            brand_policy=platform[8],
            template_registry=platform[3],
            adapter_registry=platform[4],
            asset_registry=platform[5],
            asset_root=platform[6],
            reference_pattern_index=platform[7],
            sample_evaluator=lambda candidate: render_candidate_samples(
                candidate, sample_root, asset_root=platform[6]
            ),
        )
        plan_path = _atomic_json(
            paths.prepare_destination("manifests/resolved-design-plan.json"),
            resolution.plan.to_dict(),
        )
        compatibility_path = _atomic_json(
            paths.prepare_destination(
                "manifests/design-compatibility-report.json"
            ),
            resolution.compatibility_report.to_dict(),
        )
        report_path = _atomic_json(
            paths.prepare_destination("manifests/design-selection-report.json"),
            resolution.report.to_dict(),
        )
        contact_sheet = (
            sample_root
            / resolution.plan.candidate_id
            / "minimal-contact-sheet.svg"
        )
        print("Phase 3 candidate samples rendered; no full product was generated.")
        print("Resolved design plan: {}".format(plan_path))
        print("Compatibility report: {}".format(compatibility_path))
        print("Selection report: {}".format(report_path))
        print("Minimal contact sheet: {}".format(contact_sheet))
        return

    if args.command == "validate-product-spec":
        print(
            f"Product specification valid: {specification.identity.product_id} "
            f"revision {specification.revision} ({specification.declared_page_count} pages)."
        )
        return

    if specification.purpose is not SpecPurpose.FOUNDATION_FIXTURE:
        raise SystemExit(
            "render-foundation-fixture accepts only purpose=foundation_fixture; commercial generation is disabled in Phase 1."
        )
    result = compile_product(specification, Path(args.output), run_id=args.run_id)
    print("Foundation fixture rendered through the canonical product compiler.")
    print(f"Artifact manifest: {result.manifest_path}")
    print(f"Quality report: {result.quality_report_path}")
    print(f"Minimal contact sheet: {result.contact_sheet_path}")


def _build_reference_intelligence(args: argparse.Namespace) -> None:
    corpus = load_reference_corpus(Path(args.sources))
    validate_reference_corpus(corpus)
    has_snapshots = bool(args.snapshot_map or args.snapshot_root)
    if args.live == has_snapshots:
        raise ValueError(
            "Choose exactly one retrieval mode: --live or both --snapshot-map and --snapshot-root."
        )
    if has_snapshots:
        if not args.snapshot_map or not args.snapshot_root:
            raise ValueError("Snapshot retrieval requires both map and root paths.")
        retriever = SnapshotRetriever(
            corpus, Path(args.snapshot_map), Path(args.snapshot_root)
        )
    else:
        retriever = PinnedHttpsRetriever()
    registry = ReferenceRegistry.ingest_corpus(
        corpus,
        ReferenceIngestionService(retriever),
        retrieved_on=args.retrieved_on,
    )
    output = Path(args.output)
    registry_destination = (
        Path(args.registry_output)
        if args.registry_output
        else output / "reference-registry.json"
    )
    docs_destination = (
        Path(args.docs_output) if args.docs_output else output / "docs"
    )
    registry_path = write_reference_registry(
        registry, registry_destination
    )
    docs = write_reference_documents(
        registry,
        synthesize_patterns(registry.records),
        docs_destination,
        generated_on=args.retrieved_on,
    )
    validate_generated_reference_documents(registry, docs_destination)
    print("Reference intelligence built from {} configured sources.".format(len(registry.records)))
    print("Reference registry: {}".format(registry_path))
    print("Generated corpus documents: {}".format(len(docs)))


def _add_design_platform_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--families", default=str(REPOSITORY_ROOT / "specs" / "product_families")
    )
    parser.add_argument(
        "--content-profiles",
        default=str(REPOSITORY_ROOT / "specs" / "content_profiles"),
    )
    parser.add_argument(
        "--design-profiles", default=str(REPOSITORY_ROOT / "creative_profiles")
    )
    parser.add_argument("--templates", default=str(REPOSITORY_ROOT / "templates"))
    parser.add_argument(
        "--format-adapters",
        default=str(REPOSITORY_ROOT / "specs" / "format_adapters"),
    )
    parser.add_argument(
        "--asset-registry",
        default=str(REPOSITORY_ROOT / "specs" / "assets" / "registry.json"),
    )
    parser.add_argument(
        "--asset-root", default=str(REPOSITORY_ROOT / "assets" / "approved")
    )
    parser.add_argument(
        "--reference-registry",
        default=str(
            REPOSITORY_ROOT / "specs" / "references" / "reference_registry.json"
        ),
    )
    parser.add_argument(
        "--reference-patterns",
        default=str(REPOSITORY_ROOT / "specs" / "references" / "pattern_index.json"),
    )


def _load_design_platform(args: argparse.Namespace):
    reference_registry = load_reference_registry(Path(args.reference_registry))
    policy_paths = tuple(Path(args.design_profiles).glob("*.brand-policy.json"))
    if len(policy_paths) != 1:
        raise ValueError("Design platform requires exactly one parent brand policy.")
    return (
        load_product_family_registry(Path(args.families)),
        load_content_profile_registry(Path(args.content_profiles)),
        load_design_profile_registry(Path(args.design_profiles)),
        load_template_registry(Path(args.templates)),
        load_format_adapter_registry(Path(args.format_adapters)),
        load_asset_registry(Path(args.asset_registry)),
        Path(args.asset_root),
        load_reference_pattern_index(Path(args.reference_patterns), reference_registry),
        BrandPolicy.load(policy_paths[0]),
    )


def _validate_design_platform(platform) -> tuple[int, int, int, int, int]:
    (
        families,
        contents,
        designs,
        templates,
        adapters,
        assets,
        asset_root,
        reference_patterns,
        brand_policy,
    ) = platform
    if any(
        profile.parent_brand_policy_id != brand_policy.policy_id
        for profile in designs.profiles
    ):
        raise ValueError("Design profiles do not share the loaded parent brand policy.")
    validate_asset_registry(assets)
    approved_asset_ids_by_profile = {}
    for profile in designs.profiles:
        approved_asset_ids = []
        for asset_id in profile.referenced_asset_ids:
            record = assets.get(asset_id)
            if record is None:
                raise ValueError(
                    "Design profile '{}' references an unregistered asset '{}'.".format(
                        profile.design_profile_id, asset_id
                    )
                )
            assets.require_approved_bytes(
                asset_id,
                UsageScope.PRODUCT_EMBEDDED,
                asset_root=asset_root,
            )
            approved_asset_ids.append(asset_id)
        approved_asset_ids_by_profile[profile.design_profile_id] = tuple(
            sorted(set(approved_asset_ids))
        )
    for family in families.families:
        for format_id in family.supported_format_ids:
            adapters.require_for_format(format_id)
    for content in contents.profiles:
        for family_id in content.compatible_product_families:
            family = families.require(family_id)
            requirements = resolve_content_profile(family, content)
            unknown_patterns = set(requirements.reference_patterns).difference(
                reference_patterns.pattern_ids
            )
            if unknown_patterns:
                raise ValueError(
                    "Content profile references unknown evidence pattern(s): {}.".format(
                        ", ".join(sorted(unknown_patterns))
                    )
                )
            matching_profiles = tuple(
                profile
                for profile in designs.profiles
                if content.niche_id in profile.buyer_fit.niches
            )
            if not matching_profiles:
                raise ValueError(
                    "No design profile supports niche '{}'.".format(content.niche_id)
                )
            for profile in matching_profiles:
                for role in requirements.required_page_roles:
                    if not any(
                        evaluate_compatibility(
                            manifest,
                            CompatibilityRequest(
                                product_family_id=family.family_id,
                                niche_id=content.niche_id,
                                page_role=role,
                                required_format_ids=family.supported_format_ids,
                                design_profile_id=profile.design_profile_id,
                                available_asset_ids=approved_asset_ids_by_profile[
                                    profile.design_profile_id
                                ],
                                available_reference_patterns=requirements.reference_patterns,
                                compatible_template_families=(
                                    profile.compatible_template_families
                                ),
                                autonomous=True,
                            ),
                        ).compatible
                        for manifest in templates.for_page_role(role)
                    ):
                        raise ValueError(
                            "No production template covers required role '{}' for '{}' "
                            "with profile '{}'.".format(
                                role,
                                content.niche_id,
                                profile.design_profile_id,
                            )
                        )
    return (
        len(families.families),
        len(contents.profiles),
        len(designs.profiles),
        len(templates.production_templates),
        len(adapters.adapters),
    )


def _atomic_json(path: Path, payload: object) -> Path:
    data = (
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    ).encode("utf-8")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=".{}-".format(path.name), suffix=".tmp", dir=str(path.parent)
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if path.is_symlink():
            raise ValueError("Manifest destination cannot be a symlink.")
        os.replace(str(temporary), str(path))
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return path


def _write_json_destination(path: Path, payload: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    return _atomic_json(path, payload)


def _read_json_object(path: str | Path) -> dict:
    source = Path(path)
    if source.is_symlink() or not source.is_file() or source.stat().st_size > 2 * 1024 * 1024:
        raise ValueError("Operational record path is missing, unsafe, or too large.")
    payload = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise TypeError("Operational record must contain a JSON object.")
    return payload


def _run_etsy_command(args: argparse.Namespace) -> None:
    if args.etsy_action == "create-draft":
        if args.confirm_create_draft is not True:
            raise PermissionError("Etsy draft creation requires --confirm-create-draft.")
        candidate = load_release_candidate(Path(args.release))
        capabilities = load_capability_snapshot(Path(args.capabilities))
        config = EtsyApiConfig.from_env()
        if config.shop_id != capabilities.shop_id:
            raise ValueError("Runtime Etsy shop does not match the approved capability snapshot.")
        output = Path(args.output)
        output.mkdir(parents=True, exist_ok=True)
        preflight = validate_release_candidate(candidate, Path(args.artifact_root))
        _write_json_destination(output / "etsy-preflight-report.json", preflight.to_dict())
        _write_json_destination(output / "etsy-draft-payload.json", create_draft_payload(candidate))
        receipt = EtsyDraftSubmissionService(
            client=EtsyApiClient(
                config,
                UrllibEtsyTransport(),
                capabilities.category_taxonomy_ids,
                capabilities.attribute_values,
            ),
            journal=OperationJournal(output / "etsy-operation-journal.json"),
        ).submit(candidate, Path(args.artifact_root))
        path = _write_json_destination(output / "etsy-draft-receipt.json", receipt.to_dict())
        _write_remote_verification(output, receipt)
        review_path = write_etsy_draft_review(candidate, receipt, output / "etsy-draft-review.html")
        print("Etsy draft created or resumed and remotely verified; it remains a draft.")
        print("Etsy draft receipt: {}".format(path))
        print("Compact draft review: {}".format(review_path))
        return

    if args.etsy_action == "approve":
        candidate = load_release_candidate(Path(args.release))
        receipt = EtsyDraftReceipt.from_dict(_read_json_object(args.draft_receipt))
        approval = approve_draft(
            candidate,
            receipt,
            operator=args.operator,
            timestamp=args.timestamp,
        )
        path = _write_json_destination(Path(args.output), approval.to_dict())
        print("Exact Etsy draft state approved: {}.".format(path))
        return

    if args.etsy_action in {"reject", "request-revision"}:
        candidate = load_release_candidate(Path(args.release))
        receipt = EtsyDraftReceipt.from_dict(_read_json_object(args.draft_receipt))
        recorder = reject_draft if args.etsy_action == "reject" else request_revision
        decision = recorder(
            candidate,
            receipt,
            operator=args.operator,
            reason=args.reason,
            timestamp=args.timestamp,
        )
        path = _write_json_destination(Path(args.output), decision.to_dict())
        print("Etsy draft decision recorded immutably: {}.".format(path))
        return

    if args.etsy_action == "publish":
        if args.confirm_live is not True:
            raise PermissionError("Live Etsy publication requires --confirm-live.")
        candidate = load_release_candidate(Path(args.release))
        validate_release_candidate(candidate, Path(args.artifact_root))
        receipt = EtsyDraftReceipt.from_dict(_read_json_object(args.draft_receipt))
        approval = EtsyDraftApproval.from_dict(_read_json_object(args.approval))
        capabilities = load_capability_snapshot(Path(args.capabilities))
        config = EtsyApiConfig.from_env()
        if config.shop_id != capabilities.shop_id:
            raise ValueError("Runtime Etsy shop does not match the approved capability snapshot.")
        publication = publish_approved(
            EtsyApiClient(
                config,
                UrllibEtsyTransport(),
                capabilities.category_taxonomy_ids,
                capabilities.attribute_values,
            ),
            candidate,
            receipt,
            approval,
            confirm_live=True,
            journal=OperationJournal(
                Path(args.draft_receipt).parent / "etsy-operation-journal.json"
            ),
        )
        path = _write_json_destination(Path(args.output), publication.to_dict())
        print("Etsy listing published after exact-state approval: {}.".format(path))
        return

    raise ValueError("Unsupported Etsy action.")


def _write_remote_verification(output: Path, receipt: EtsyDraftReceipt) -> Path:
    report = RemoteVerificationReport(
        status=receipt.verification_status,
        listing_id=receipt.listing_id,
        remote_state_sha256=receipt.verified_remote_state_sha256,
        mismatches=(),
    )
    return _write_json_destination(output / "etsy-remote-verification.json", report.to_dict())


if __name__ == "__main__":
    main(sys.argv[1:])
