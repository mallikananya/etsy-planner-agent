"""Closed Phase 1 vocabulary for capabilities and customer-facing claims."""

SUPPORTED_CAPABILITIES = frozenset(
    {
        "fillable_pdf",
        "high_resolution_png",
        "hyperlinked_pdf",
        "internal_navigation",
        "jpeg_export",
        "multi_format_export",
        "pdf_export",
        "png_export",
        "printable_pdf",
    }
)

SUPPORTED_CLAIM_IDS = frozenset(
    {
        "digital_download",
        "fillable_pdf",
        "high_resolution",
        "hyperlinked",
        "hyperlinked_pdf",
        "instant_download",
        "multi_format",
        "original_design",
        "printable",
    }
)

# Each tuple is an any-of requirement. Claims omitted here are non-technical
# assertions that still require artifact evidence before downstream use.
CLAIM_CAPABILITY_REQUIREMENTS = {
    "fillable_pdf": ("fillable_pdf",),
    "high_resolution": ("high_resolution_png",),
    "hyperlinked": ("hyperlinked_pdf", "internal_navigation"),
    "hyperlinked_pdf": ("hyperlinked_pdf", "internal_navigation"),
    "multi_format": ("multi_format_export",),
    "printable": ("printable_pdf", "pdf_export"),
}

__all__ = [
    "CLAIM_CAPABILITY_REQUIREMENTS",
    "SUPPORTED_CAPABILITIES",
    "SUPPORTED_CLAIM_IDS",
]
