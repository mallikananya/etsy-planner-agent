from __future__ import annotations

from dataclasses import dataclass

from planner_generator.theme_engine.models import Theme


@dataclass(frozen=True)
class RenderPalette:
    paper: str
    warm: str
    veil: str
    linen: str
    blush: str
    sage: str
    clay: str
    tea: str
    ink: str
    smoke: str
    mist: str
    line: str
    hairline: str


@dataclass(frozen=True)
class RenderTypeScale:
    cover: float
    display: float
    title: float
    section: float
    body: float
    label: float
    micro: float


@dataclass(frozen=True)
class RenderSpacingScale:
    outer_margin_ratio: float
    header_gap: float
    section_gap: float
    small_gap: float
    body_inset: float


@dataclass(frozen=True)
class RenderDividerStyle:
    hairline: float
    fine: float
    accent: float


@dataclass(frozen=True)
class PageProfile:
    rhythm: str
    header_height: float
    section_gap: float
    title_size: float
    accent: str
    composition: str


@dataclass(frozen=True)
class CanonicalDesignSystem:
    palette: RenderPalette
    type: RenderTypeScale
    spacing: RenderSpacingScale
    dividers: RenderDividerStyle
    brand_name: str = ""

    def page_profile(self, page_type: str, role: str = "") -> PageProfile:
        key = role or page_type
        if key in {"cover", "section_divider"}:
            return PageProfile("expansive", 170.0, 22.0, 38.0, self.palette.clay, "editorial")
        if key in {"planner_index", "guide"}:
            return PageProfile("orienting", 122.0, 18.0, 30.0, self.palette.tea, "balanced")
        if "year" in key or "season" in key:
            return PageProfile("expansive", 138.0, 20.0, 34.0, self.palette.clay, "open")
        if "month" in key:
            return PageProfile("directional", 118.0, 17.0, 29.0, self.palette.sage, "asymmetric")
        if "week" in key:
            return PageProfile("grounded", 110.0, 15.0, 27.0, self.palette.tea, "stacked")
        if "daily" in key:
            return PageProfile("intimate", 104.0, 14.0, 25.0, self.palette.blush, "journal")
        if "reflection" in key or "notes" in key:
            return PageProfile("calm", 112.0, 20.0, 28.0, self.palette.linen, "open")
        if "tracker" in key or "habit" in key:
            return PageProfile("structured", 106.0, 15.0, 26.0, self.palette.sage, "grid")
        return PageProfile("balanced", 112.0, 16.0, 27.0, self.palette.tea, "balanced")


def design_system_from_theme(theme: Theme, brand_name: str = "") -> CanonicalDesignSystem:
    """Resolve renderer styling solely from the accepted theme and identity."""

    palette = RenderPalette(
        paper=theme.color("background", "#FFFDF8"),
        warm=theme.color("top_band", "#F5EDE3"),
        veil=theme.color("side_band", "#EEE3D8"),
        linen=theme.color("divider", "#E7D8CB"),
        blush=theme.color("prompt_fill", "#E8CDC6"),
        sage=theme.color("section_band", "#CFD9CB"),
        clay=theme.color("accent", "#B87C6E"),
        tea=theme.color("ornament", "#9D8A77"),
        ink=theme.color("heading", "#2F2A25"),
        smoke=theme.color("body", "#676057"),
        mist=theme.color("muted", "#978B7E"),
        line=theme.color("line", "#DDD0C2"),
        hairline=theme.color("page_rule", "#E9DED2"),
    )
    title_size = float(theme.typography.get("title_size", 30.0))
    body_size = float(theme.typography.get("body_size", 9.2))
    type_scale = RenderTypeScale(
        cover=max(42.0, title_size * 2.1),
        display=max(32.0, title_size * 1.45),
        title=title_size,
        section=float(theme.typography.get("section_title_size", 10.0)),
        body=body_size,
        label=max(6.5, body_size - 2.0),
        micro=max(5.5, body_size - 3.4),
    )
    page_margin = theme.spacing_value("page_margin", 52.0)
    spacing = RenderSpacingScale(
        outer_margin_ratio=max(0.06, min(0.14, page_margin / 612.0)),
        header_gap=18.0,
        section_gap=theme.spacing_value("section_gap", 16.0),
        small_gap=8.0,
        body_inset=14.0,
    )
    dividers = RenderDividerStyle(
        hairline=theme.stroke("line", 0.14),
        fine=theme.stroke("divider", 0.28),
        accent=max(0.8, theme.stroke("divider", 0.5) * 2.0),
    )
    return CanonicalDesignSystem(palette, type_scale, spacing, dividers, brand_name=brand_name)
