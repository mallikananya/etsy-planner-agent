from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Tuple

from planner_generator.artifacts.hashing import canonical_sha256
from planner_generator.artifacts.paths import ProductRunPaths
from planner_generator.product_specification.models import (
    CanonicalPage,
    NavigationLink,
    OutputFormat,
    ProductIdentity,
    ProductSpecification,
)
from planner_generator.product_specification.validation import thaw_json, validate_product_specification
from planner_generator.theme_engine.models import Theme


@dataclass(frozen=True)
class ResolvedProductContext:
    """The single immutable view of all canonical render truth for one run."""

    specification: ProductSpecification
    specification_sha256: str
    identity: ProductIdentity
    revision: str
    run_id: str
    formats: Tuple[OutputFormat, ...]
    pages: Tuple[CanonicalPage, ...]
    theme: Theme
    capabilities: Tuple[str, ...]
    navigation: Tuple[NavigationLink, ...]
    paths: ProductRunPaths

    @property
    def product_id(self) -> str:
        return self.identity.product_id

    @property
    def product_name(self) -> str:
        return self.identity.product_name

    @property
    def output_root(self) -> Path:
        return Path(self.paths.output_root)

    @property
    def output_dir(self) -> Path:
        return self.paths.run_root


WorkflowContext = ResolvedProductContext


def resolve_product_context(
    specification: ProductSpecification,
    output_root: str | Path,
    run_id: str | None = None,
) -> ResolvedProductContext:
    validate_product_specification(specification)
    specification_sha256 = canonical_sha256(specification)
    resolved_run_id = run_id or "run-{}".format(specification_sha256[:12])
    paths = ProductRunPaths(
        output_root=Path(output_root),
        product_id=specification.identity.product_id,
        revision=specification.revision,
        run_id=resolved_run_id,
    )
    theme_data = thaw_json(specification.theme)
    theme = Theme.from_dict(
        {
            "id": str(theme_data.get("theme_id") or theme_data.get("id") or "canonical-theme"),
            "name": str(theme_data.get("name") or theme_data.get("theme_id") or "Canonical Theme"),
            "colors": theme_data.get("colors", {}),
            "typography": theme_data.get("typography", {}),
            "spacing": theme_data.get("spacing", {}),
            "strokes": theme_data.get("strokes", {}),
        }
    )
    pages = tuple(
        entry.page
        for entry in specification.inventory
        for _ in range(entry.repeat)
    )
    return ResolvedProductContext(
        specification=specification,
        specification_sha256=specification_sha256,
        identity=specification.identity,
        revision=specification.revision,
        run_id=resolved_run_id,
        formats=specification.formats,
        pages=pages,
        theme=theme,
        capabilities=specification.capabilities,
        navigation=specification.navigation,
        paths=paths,
    )


def build_workflow_context(
    specification: ProductSpecification,
    output_root: str | Path,
    run_id: str | None = None,
) -> ResolvedProductContext:
    """Compatibility alias for callers migrating to canonical product truth."""

    return resolve_product_context(specification, output_root, run_id=run_id)

