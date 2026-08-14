"""Read-only Etsy shop discovery kept outside product and release truth."""

from __future__ import annotations

from typing import Any, Mapping, Sequence, Tuple

from planner_generator.publishing.etsy.client import DEFAULT_API_BASE_URL, EtsyTransport, UrllibEtsyTransport


def discover_shops(
    api_key: str,
    api_secret: str,
    access_token: str,
    *,
    transport: EtsyTransport | None = None,
    api_base_url: str = DEFAULT_API_BASE_URL,
) -> Tuple[Mapping[str, Any], ...]:
    if not api_key or not api_secret or not access_token:
        raise ValueError("Etsy API key, secret, and access token are required for shop discovery.")
    client = transport or UrllibEtsyTransport()
    response = client.get_json(
        "{}/users/me/shops".format(api_base_url),
        {
            "Accept": "application/json",
            "Authorization": "Bearer {}".format(access_token),
            "x-api-key": "{}:{}".format(api_key, api_secret),
        },
    )
    raw = response.get("results", [])
    if not isinstance(raw, list):
        raise ValueError("Etsy shop response did not contain a results list.")
    shops = tuple(dict(item) for item in raw if isinstance(item, Mapping))
    if not shops:
        raise ValueError("No Etsy shops were returned for the authenticated account.")
    return shops


def select_shop(
    shops: Sequence[Mapping[str, Any]],
    *,
    shop_id: int,
) -> Mapping[str, Any]:
    if isinstance(shop_id, bool) or not isinstance(shop_id, int) or shop_id < 1:
        raise ValueError("shop_id must be a positive integer.")
    for shop in shops:
        if int(shop.get("shop_id", 0)) == shop_id:
            return dict(shop)
    raise ValueError("The requested Etsy shop ID was not returned for this account.")
