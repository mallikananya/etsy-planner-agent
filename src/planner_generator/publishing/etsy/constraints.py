"""Marketplace limits used for local validation; remote capabilities remain authoritative."""

ETSY_TITLE_MAX_LENGTH = 140
ETSY_TAG_MAX_COUNT = 13
ETSY_TAG_MAX_LENGTH = 20
ETSY_DESCRIPTION_MAX_LENGTH = 5000
ETSY_DIGITAL_FILE_MAX_COUNT = 5
ETSY_DIGITAL_FILE_MAX_BYTES = 20 * 1024 * 1024
ETSY_LISTING_IMAGE_MAX_COUNT = 10


def normalize_tag(value: str) -> str:
    return " ".join(value.lower().strip().split())
