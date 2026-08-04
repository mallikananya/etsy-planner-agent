"""Explicit artifact dependency invalidation for bounded revisions."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Tuple, TYPE_CHECKING

if TYPE_CHECKING:
    from .models import FailureCode


class PipelineStage(str, Enum):
    SPECIFICATION = "specification"
    DESIGN = "design"
    COMPILATION = "compilation"
    PRODUCT_QA = "product_qa"
    CAMPAIGN = "campaign"
    COPY = "copy"
    CAMPAIGN_QA = "campaign_qa"
    RELEASE = "release"


EXECUTION_STAGES = (
    PipelineStage.SPECIFICATION,
    PipelineStage.DESIGN,
    PipelineStage.COMPILATION,
    PipelineStage.PRODUCT_QA,
    PipelineStage.CAMPAIGN,
    PipelineStage.COPY,
    PipelineStage.CAMPAIGN_QA,
    PipelineStage.RELEASE,
)


@dataclass(frozen=True)
class InvalidationPlan:
    restart_stage: PipelineStage
    invalidated_stages: Tuple[PipelineStage, ...]


def invalidation_plan(failure_code: "FailureCode") -> InvalidationPlan:
    from .models import FailureCode

    explicit = {
        FailureCode.INVALID_DATE: PipelineStage.COMPILATION,
        FailureCode.BROKEN_HYPERLINK: PipelineStage.COMPILATION,
        FailureCode.PRINT_MARGIN_FAILURE: PipelineStage.COMPILATION,
        FailureCode.WEAK_HERO: PipelineStage.CAMPAIGN,
        FailureCode.LOW_CONTRAST: PipelineStage.CAMPAIGN,
        FailureCode.MOCKUP_MISMATCH: PipelineStage.CAMPAIGN,
        FailureCode.DUPLICATE_CAMPAIGN_COMPOSITION: PipelineStage.CAMPAIGN,
        FailureCode.KEYWORD_STUFFED_TITLE: PipelineStage.COPY,
        FailureCode.UNSUPPORTED_CLAIM: PipelineStage.COPY,
        FailureCode.MISSING_COMMERCIAL_LICENSE: PipelineStage.DESIGN,
        FailureCode.AMBIGUOUS_ASSET_RIGHTS: PipelineStage.DESIGN,
        FailureCode.MISSING_GENERATED_VARIANT: PipelineStage.COMPILATION,
        FailureCode.TEXT_OVERFLOW: PipelineStage.COMPILATION,
        FailureCode.PRODUCT_SPECIFICATION_CONFLICT: PipelineStage.SPECIFICATION,
        FailureCode.FALSE_REQUIRED_CLAIM: PipelineStage.SPECIFICATION,
        FailureCode.INVALID_CUSTOMER_FILES: PipelineStage.COMPILATION,
        FailureCode.CORRUPTED_ZIP: PipelineStage.COMPILATION,
        FailureCode.BROWSER_TIMEOUT: PipelineStage.CAMPAIGN,
        FailureCode.AI_PROVIDER_TIMEOUT: PipelineStage.DESIGN,
        FailureCode.REFERENCE_TIMEOUT: PipelineStage.SPECIFICATION,
        FailureCode.ETSY_RATE_LIMIT: PipelineStage.RELEASE,
        FailureCode.TEMPORARY_FILESYSTEM_FAILURE: PipelineStage.COMPILATION,
        FailureCode.PROCESS_FAILURE: PipelineStage.COMPILATION,
        FailureCode.CONFLICTING_REFERENCES: PipelineStage.SPECIFICATION,
        FailureCode.LOW_VISUAL_CONFIDENCE: PipelineStage.CAMPAIGN,
        FailureCode.UNCLEAR_BUYER_POSITIONING: PipelineStage.SPECIFICATION,
        FailureCode.UNCERTAIN_COMPATIBILITY: PipelineStage.PRODUCT_QA,
        FailureCode.NOVEL_PRODUCT_FAMILY: PipelineStage.DESIGN,
        FailureCode.PROTECTED_REFERENCE_SIMILARITY: PipelineStage.SPECIFICATION,
        FailureCode.SECRET_EXPOSURE: PipelineStage.SPECIFICATION,
        FailureCode.MISSING_PHASE4_VERIFIED_PRODUCT: PipelineStage.RELEASE,
    }
    restart = explicit[failure_code]
    if restart is PipelineStage.SPECIFICATION:
        invalidated = EXECUTION_STAGES
    elif restart is PipelineStage.COMPILATION:
        invalidated = (
            PipelineStage.COMPILATION,
            PipelineStage.PRODUCT_QA,
            PipelineStage.CAMPAIGN,
            PipelineStage.COPY,
            PipelineStage.CAMPAIGN_QA,
            PipelineStage.RELEASE,
        )
    elif restart is PipelineStage.DESIGN:
        invalidated = tuple(stage for stage in EXECUTION_STAGES if stage is not PipelineStage.SPECIFICATION)
    elif restart is PipelineStage.PRODUCT_QA:
        invalidated = (
            PipelineStage.PRODUCT_QA,
            PipelineStage.CAMPAIGN,
            PipelineStage.COPY,
            PipelineStage.CAMPAIGN_QA,
            PipelineStage.RELEASE,
        )
    elif restart is PipelineStage.CAMPAIGN:
        invalidated = (
            PipelineStage.CAMPAIGN,
            PipelineStage.COPY,
            PipelineStage.CAMPAIGN_QA,
            PipelineStage.RELEASE,
        )
    elif restart is PipelineStage.COPY:
        invalidated = (
            PipelineStage.COPY,
            PipelineStage.CAMPAIGN_QA,
            PipelineStage.RELEASE,
        )
    elif restart is PipelineStage.CAMPAIGN_QA:
        invalidated = (PipelineStage.CAMPAIGN_QA, PipelineStage.RELEASE)
    else:
        invalidated = (PipelineStage.RELEASE,)
    return InvalidationPlan(restart_stage=restart, invalidated_stages=invalidated)
