"""Live Indian Agriculture News, Innovations, Exhibitions (RSS) & Verified Farmer Schemes."""

import asyncio
import html
import re
import xml.etree.ElementTree as ET
from urllib.parse import quote_plus

import httpx
from fastapi import APIRouter, Query

from app.services.cache import api_cache

router = APIRouter(tags=["News & Schemes"])

RSS_FEEDS = {
    "crops": "https://news.google.com/rss/search?q=Indian+agriculture+crops+farming+mandi&hl=en-IN&gl=IN&ceid=IN:en",
    "innovation": "https://news.google.com/rss/search?q=ICAR+new+crop+variety+breed+agriculture+innovation+India&hl=en-IN&gl=IN&ceid=IN:en",
    "exhibition": "https://news.google.com/rss/search?q=Krishi+Mela+agriculture+exhibition+expo+India&hl=en-IN&gl=IN&ceid=IN:en",
    "schemes": "https://news.google.com/rss/search?q=PM+KISAN+PMFBY+farmer+scheme+Karnataka+agriculture&hl=en-IN&gl=IN&ceid=IN:en",
}

FARMER_SCHEMES = [
    {
        "name": "PM-KISAN (Pradhan Mantri Kisan Samman Nidhi)",
        "level": "Central Government",
        "benefit": "₹6,000 per year direct bank transfer in 3 equal installments of ₹2,000.",
        "eligibility": "All landholding farmer families across India (subject to exclusion criteria).",
        "how_to_apply": [
            "Keep Aadhaar, Bank Passbook, and Land Record (RTC/Khata) ready.",
            "Visit the official PM-KISAN portal and click 'New Farmer Registration' (or visit your nearest CSC / Gram Panchayat).",
            "Complete Aadhaar e-KYC and verify land seeding status.",
        ],
        "apply_url": "https://pmkisan.gov.in/",
    },
    {
        "name": "PMFBY (Pradhan Mantri Fasal Bima Yojana)",
        "level": "Central Government",
        "benefit": "Comprehensive crop insurance covering natural calamities, pests, and post-harvest losses (low farmer premium: 2% Kharif, 1.5% Rabi, 5% commercial/horticultural).",
        "eligibility": "All farmers (loanee & non-loanee, tenant/sharecroppers) growing notified crops in notified areas.",
        "how_to_apply": [
            "Apply before the seasonal cut-off date via the PMFBY portal, CSC, or your crop-loan bank branch.",
            "Upload Aadhaar, Bank details, Land RTC / Sowing Certificate.",
            "Track policy status and claim intimation directly using your Application ID.",
        ],
        "apply_url": "https://pmfby.gov.in/",
    },
    {
        "name": "Soil Health Card (SHC) Scheme",
        "level": "Central Government",
        "benefit": "Free soil testing (N, P, K, pH, EC, OC, micronutrients) and crop-wise fertilizer recommendation card.",
        "eligibility": "All farmers across India.",
        "how_to_apply": [
            "Contact your local Raitha Samparka Kendra (RSK) / Krishi Vigyan Kendra (KVK) to submit a soil sample.",
            "Or register and download your digital Soil Health Card online from the official SHC portal.",
        ],
        "apply_url": "https://soilhealth.dac.gov.in/",
    },
    {
        "name": "SMAM — Farm Machinery & Custom Hiring Subsidy",
        "level": "Central Government",
        "benefit": "40% to 80% subsidy on tractors, power tillers, rotavators, harvesters, and agricultural drones for individual farmers & FPOs/CHCs.",
        "eligibility": "Individual farmers, FPOs, cooperatives, and Custom Hiring Centres.",
        "how_to_apply": [
            "Register on the DBT Agriculture / SMAM portal with Aadhaar and land records.",
            "Select approved machinery manufacturer/dealer and upload quotation.",
            "Subsidy is credited directly via DBT after physical verification.",
        ],
        "apply_url": "https://agrimachinery.nic.in/",
    },
    {
        "name": "PM-KUSUM (Solar Agricultural Pumps & Feeder Solarization)",
        "level": "Central Government",
        "benefit": "Up to 60% combined Central + State subsidy for standalone solar water pumps (up to 7.5 HP) and solarizing existing grid pumps.",
        "eligibility": "Individual farmers, farmer groups, and cooperatives.",
        "how_to_apply": [
            "Apply only through your State Nodal Agency / DISCOM portal listed on the official MNRE PM-KUSUM website.",
            "Beware of fake websites — never pay fees to unverified third-party links.",
        ],
        "apply_url": "https://pmkusum.mnre.gov.in/",
    },
    {
        "name": "Karnataka FRUITS (Farmer Registration & Unified Beneficiary Info)",
        "level": "Karnataka State Government",
        "benefit": "Single FID (Farmer ID) linking Bhoomi land records for automatic eligibility across MSP procurement, crop insurance, and Raitha Mitra subsidies.",
        "eligibility": "Farmers owning or cultivating agricultural land in Karnataka.",
        "how_to_apply": [
            "Visit your nearest Raitha Samparka Kendra (RSK) or Nadakacheri with Aadhaar, RTC (Pahani), and Bank Passbook.",
            "Check your existing FID status and land linkage online on the FRUITS portal.",
        ],
        "apply_url": "https://fruits.karnataka.gov.in/",
    },
    {
        "name": "Karnataka Raitha Mitra (Krishi Bhagya, Drip Irrigation & Seed Subsidy)",
        "level": "Karnataka State Government",
        "benefit": "Subsidies for micro-irrigation (drip/sprinkler up to 90% for SC/ST & 75% for small farmers), farm ponds (Krishi Honda), and certified seeds.",
        "eligibility": "Karnataka farmers registered with FRUITS ID.",
        "how_to_apply": [
            "Log in with your FRUITS ID at your local Raitha Samparka Kendra or KKisan portal.",
            "Submit RTC copy, Aadhaar, and irrigation/equipment quotation.",
        ],
        "apply_url": "https://raitamitra.karnataka.gov.in/",
    },
]


def _clean_html(raw: str) -> str:
    text = re.sub(r"<[^>]+>", "", raw or "")
    return html.unescape(text).strip()


async def _fetch_rss_category(client: httpx.AsyncClient, category: str, url: str) -> list[dict]:
    try:
        resp = await client.get(url, headers={"User-Agent": "AgriTechIndia/1.0"})
        if resp.status_code != 200:
            return []
        root = ET.fromstring(resp.text)
        items = []
        for item in root.findall(".//item")[:8]:
            title = _clean_html(item.findtext("title") or "")
            link = (item.findtext("link") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            source_el = item.find("source")
            source = source_el.text.strip() if source_el is not None and source_el.text else "Google News India"
            if title and link:
                items.append({
                    "title": title,
                    "link": link,
                    "published": pub_date,
                    "source": source,
                    "category": category,
                })
        return items
    except Exception:
        return []


@router.get("/agri-news")
async def get_agri_news(category: str = Query(default="all")):
    cat = category.lower().strip()
    cache_key = f"agri_news:{cat}"
    cached = api_cache.get(cache_key)
    if cached is not None:
        return {"data": cached, "source": "live-rss-cache"}

    selected = RSS_FEEDS if cat == "all" or cat not in RSS_FEEDS else {cat: RSS_FEEDS[cat]}
    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
        results = await asyncio.gather(
            *[_fetch_rss_category(client, k, u) for k, u in selected.items()]
        )

    articles = []
    seen_titles = set()
    for batch in results:
        for art in batch:
            norm = art["title"].lower()
            if norm not in seen_titles:
                seen_titles.add(norm)
                articles.append(art)

    if articles:
        api_cache.set(cache_key, articles, ttl_seconds=1800)
        return {"data": articles, "source": "live-rss"}

    return {
        "data": [],
        "source": "unavailable",
        "message": "Live news feeds could not be reached right now. Try refreshing shortly.",
    }


@router.get("/schemes")
def get_farmer_schemes():
    """Return verified Central & Karnataka farmer schemes with official apply portals."""
    return {"data": FARMER_SCHEMES}
