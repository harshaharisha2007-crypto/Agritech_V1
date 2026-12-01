"""Live All-India Mandi prices (Agmarknet / data.gov.in) and verified official market portals."""

import asyncio
import httpx
from fastapi import APIRouter, Query

from app.config import get_settings
from app.services.cache import api_cache

router = APIRouter(tags=["Market Prices"])

AGMARKNET_RESOURCE = "https://api.data.gov.in/resource/9ef84268-d588-465a-a308-a864a43d0070"

OFFICIAL_MARKET_PORTALS = [
    {
        "name": "eNAM (National Agriculture Market)",
        "category": "All-India APMC / Grains & Pulses",
        "coverage": "Pan-India (1,300+ APMCs)",
        "description": "Official Government of India live e-trading & mandi price portal for cereals, pulses, oilseeds, and spices.",
        "url": "https://enam.gov.in/web/dashboard/trade-data",
    },
    {
        "name": "Agmarknet (Ministry of Agriculture)",
        "category": "All-India Daily Mandi Rates",
        "coverage": "All Indian States & UTs",
        "description": "Official daily arrivals and wholesale price database across Indian agricultural produce markets.",
        "url": "https://agmarknet.gov.in/",
    },
    {
        "name": "Krishi Marata Vahini (Karnataka APMC)",
        "category": "Karnataka APMC / Grains, Pulses & Spices",
        "coverage": "Karnataka APMCs (Shivamogga, Davanagere, Kalaburagi, etc.)",
        "description": "Official Karnataka State Agricultural Marketing Board daily lot & tender rates including Arecanut, Tur, Cotton, and Maize.",
        "url": "https://krishimaratavahini.karnataka.gov.in/",
    },
    {
        "name": "HOPCOMS (Karnataka)",
        "category": "Fruits, Vegetables & Flowers",
        "coverage": "Bengaluru, Mysuru & Karnataka Districts",
        "description": "Horticultural Producers' Cooperative Marketing and Processing Society daily procurement & retail rates.",
        "url": "https://hopcoms.karnataka.gov.in/",
    },
    {
        "name": "Central Silk Board / Karnataka Sericulture",
        "category": "Silk & Cocoon Market",
        "coverage": "Ramanagara, Sidlaghatta, Kollegal & All-India",
        "description": "Official daily cocoon and raw silk auction rates across Karnataka and national silk exchanges.",
        "url": "https://csb.gov.in/",
    },
    {
        "name": "Tobacco Board of India (Nipani / AP / Karnataka)",
        "category": "Tobacco Auction Market",
        "coverage": "Karnataka (Hunsur, Periyapatna, Nipani) & Andhra Pradesh",
        "description": "Official FCV and non-FCV tobacco auction platform rates, grower registration, and market bulletins.",
        "url": "https://tobaccoboard.com/",
    },
    {
        "name": "Rubber Board of India",
        "category": "Natural Rubber",
        "coverage": "Kottayam, Kochi & National Markets",
        "description": "Official daily RSS-4, RSS-5, ISNR-20, and latex market prices published by the Rubber Board.",
        "url": "https://rubberboard.org.in/",
    },
    {
        "name": "NECC (National Egg Coordination Committee)",
        "category": "Poultry & Egg Rates",
        "coverage": "Namakkal, Bengaluru, Mysuru, Hyderabad, Pune & All-India",
        "description": "Official daily wholesale egg prices across Indian poultry zones.",
        "url": "https://www.e2necc.com/home/eggprice",
    },
    {
        "name": "BigBasket Farmer Connect (Bulk Buyer)",
        "category": "Bulk Consumer / Retail Procurement",
        "coverage": "Pan-India Collection Centres",
        "description": "Official BigBasket farmer supplier onboarding portal for direct farm-to-retail procurement.",
        "url": "https://www.bigbasket.com/farmer-connect/",
    },
    {
        "name": "Ninjacart / WayCool / AgroStar",
        "category": "B2B Fresh Produce Supply Chain",
        "coverage": "Karnataka, Maharashtra, Tamil Nadu, Telangana & North India",
        "description": "Direct B2B farm produce sourcing platform connecting farmers and FPOs to institutional buyers.",
        "url": "https://ninjacart.com/",
    },
]


def _format_record(item: dict) -> dict:
    market = item.get("market", "")
    district = item.get("district", "")
    state = item.get("state", "")
    location = ", ".join(p for p in (market, district, state) if p) or "India"
    return {
        "commodity": item.get("commodity") or "N/A",
        "variety": item.get("variety") or "",
        "grade": item.get("grade") or "",
        "market": location,
        "state": state,
        "min_price": item.get("min_price") or "--",
        "max_price": item.get("max_price") or "--",
        "modal_price": item.get("modal_price") or "--",
        "arrival_date": item.get("arrival_date") or "",
    }


@router.get("/market-prices")
async def get_market_prices(
    limit: int = Query(default=500, ge=1, le=1000),
    state: str | None = Query(default=None),
    commodity: str | None = Query(default=None),
):
    cache_key = f"market:{limit}:{(state or '').lower()}:{(commodity or '').lower()}"
    cached = api_cache.get(cache_key)
    if cached is not None:
        return {"data": cached, "source": "agmarknet-cache"}

    settings = get_settings()
    if not settings.data_gov_api_key:
        return {
            "data": [],
            "source": "unavailable",
            "message": "DATA_GOV_API_KEY is not configured on the server. Use the official portals below.",
        }

    base_params = {
        "api-key": settings.data_gov_api_key,
        "format": "json",
        "limit": limit,
    }
    if state and state.strip():
        base_params["filters[state]"] = state.strip()
    if commodity and commodity.strip():
        base_params["filters[commodity]"] = commodity.strip()

    try:
        async with httpx.AsyncClient(timeout=18.0) as client:
            tasks = [client.get(AGMARKNET_RESOURCE, params=base_params)]
            # When unfiltered, also pull Karnataka / key pulses & arecanut so southern crops aren't missed
            if not commodity and not state:
                tasks.append(
                    client.get(
                        AGMARKNET_RESOURCE,
                        params={
                            "api-key": settings.data_gov_api_key,
                            "format": "json",
                            "limit": 100,
                            "filters[state]": "Karnataka",
                        },
                    )
                )
                tasks.append(
                    client.get(
                        AGMARKNET_RESOURCE,
                        params={
                            "api-key": settings.data_gov_api_key,
                            "format": "json",
                            "limit": 30,
                            "filters[commodity]": "Arecanut(Betelnut/Supari)",
                        },
                    )
                )
            responses = await asyncio.gather(*tasks, return_exceptions=True)

        seen = set()
        formatted = []
        for resp in responses:
            if isinstance(resp, Exception) or resp.status_code != 200:
                continue
            for item in resp.json().get("records", []):
                rec = _format_record(item)
                dedup_key = (rec["commodity"], rec["variety"], rec["market"], rec["arrival_date"])
                if dedup_key not in seen:
                    seen.add(dedup_key)
                    formatted.append(rec)

        if formatted:
            api_cache.set(cache_key, formatted, ttl_seconds=3600)
            return {"data": formatted, "source": "agmarknet"}
    except Exception:
        pass

    return {
        "data": [],
        "source": "unavailable",
        "message": "Live Agmarknet feed did not return records right now. Try clearing filters or open the official portals below.",
    }


@router.get("/market-portals")
def get_market_portals():
    """Return verified official portals for specialty markets and bulk buyers (no fabricated data)."""
    return {"data": OFFICIAL_MARKET_PORTALS}
