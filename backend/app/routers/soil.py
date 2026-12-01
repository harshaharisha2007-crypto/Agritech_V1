"""Live GPS Soil & Irrigation Intelligence (SoilGrids + Open-Meteo) & Karnataka/India Gov Land Portals."""

import asyncio
import httpx
from fastapi import APIRouter, Query

from app.services.cache import api_cache

router = APIRouter(tags=["Soil & Land Portals"])

GOV_LAND_PORTALS = [
    {
        "name": "Karnataka Bhoomi (RTC / Pahani / Mutation)",
        "authority": "Revenue Department, Govt. of Karnataka",
        "purpose": "View official Record of Rights, Tenancy & Crops (RTC / Pahani), Khata, land extent, soil/irrigation classification & crop details.",
        "url": "https://landrecords.karnataka.gov.in/Service2/",
    },
    {
        "name": "KSRSAC Dishank (Survey No. & Land Boundary)",
        "authority": "Karnataka State Remote Sensing Applications Centre",
        "purpose": "Identify exact Survey Number, Hissa, village boundary, and land type using GPS on your farm.",
        "url": "https://dishank.karnataka.gov.in/",
    },
    {
        "name": "Karnataka FRUITS (Farmer ID & Land Linkage)",
        "authority": "Govt. of Karnataka",
        "purpose": "Unified farmer database linking Aadhaar & Bhoomi RTC for MSP procurement, crop insurance & subsidies.",
        "url": "https://fruits.karnataka.gov.in/",
    },
    {
        "name": "India Soil Health Card (SHC) Portal",
        "authority": "Ministry of Agriculture & Farmers Welfare, Govt. of India",
        "purpose": "Download your lab-tested Soil Health Card (NPK, pH, EC, micronutrients) and crop-wise fertilizer dosage.",
        "url": "https://soilhealth.dac.gov.in/",
    },
    {
        "name": "Raitha Mitra & Micro-Irrigation (PMKSY)",
        "authority": "Dept. of Agriculture, Govt. of Karnataka",
        "purpose": "Irrigation subsidies (Drip/Sprinkler), Krishi Bhagya farm ponds, and district fertilizer availability.",
        "url": "https://raitamitra.karnataka.gov.in/",
    },
]


def _classify_texture(clay: float | None, sand: float | None, silt: float | None) -> str | None:
    if clay is None or sand is None or silt is None:
        return None
    if clay >= 40:
        return "Clayey (Heavy Water-Retentive Soil)"
    if sand >= 70:
        return "Sandy / Loamy Sand (Fast Draining)"
    if clay >= 27:
        return "Clay Loam"
    if sand >= 45 and clay < 20:
        return "Sandy Loam"
    if silt >= 50:
        return "Silty Loam"
    return "Loam (Balanced Agricultural Soil)"


def _derive_soil_advisory(
    ph: float | None,
    oc_pct: float | None,
    moisture_pct: float | None,
    rain_7d_mm: float | None,
) -> list[str]:
    tips = []
    if ph is not None:
        if ph < 5.5:
            tips.append(f"Soil is acidic (pH {ph:.1f}): consider agricultural lime application after lab confirmation.")
        elif ph > 7.8:
            tips.append(f"Soil is alkaline (pH {ph:.1f}): gypsum and organic matter help improve micronutrient uptake.")
        else:
            tips.append(f"Soil pH ({ph:.1f}) is in a healthy neutral-to-slightly-acidic range for most Indian crops.")

    if oc_pct is not None:
        if oc_pct < 0.5:
            tips.append(f"Low organic carbon ({oc_pct:.2f}%): incorporate FYM, compost, or green manure (Sunhemp/Dhaincha).")
        else:
            tips.append(f"Moderate/good organic carbon ({oc_pct:.2f}%).")

    if moisture_pct is not None:
        if moisture_pct < 15 and (rain_7d_mm or 0) < 10:
            tips.append(f"Topsoil moisture is low ({moisture_pct:.1f}%) with <10 mm rain forecast — irrigation recommended.")
        elif moisture_pct > 35:
            tips.append(f"Topsoil moisture is high ({moisture_pct:.1f}%) — ensure proper drainage and hold irrigation.")
        else:
            tips.append(f"Topsoil moisture is moderate ({moisture_pct:.1f}%).")
    return tips


@router.get("/soil-intelligence")
async def get_soil_intelligence(
    lat: float = Query(..., ge=-90, le=90),
    lng: float = Query(..., ge=-180, le=180),
):
    cache_key = f"soil:{lat:.3f},{lng:.3f}"
    cached = api_cache.get(cache_key)
    if cached is not None:
        return cached

    async with httpx.AsyncClient(timeout=12.0) as client:
        meteo_task = client.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lng,
                "current": "soil_temperature_0cm,soil_moisture_0_to_1cm,soil_moisture_1_to_3cm,soil_moisture_3_to_9cm",
                "daily": "precipitation_sum,et0_fao_evapotranspiration",
                "timezone": "auto",
                "forecast_days": 7,
            },
        )
        soilgrids_task = client.get(
            "https://rest.isric.org/soilgrids/v2.0/properties/query",
            params={
                "lon": round(lng, 4),
                "lat": round(lat, 4),
                "property": ["phh2o", "soc", "nitrogen", "clay", "sand", "silt"],
                "depth": "0-5cm",
                "value": "mean",
            },
        )
        meteo_res, sg_res = await asyncio.gather(meteo_task, soilgrids_task, return_exceptions=True)

    soil_temp = moisture_0_1 = moisture_1_3 = moisture_3_9 = rain_7d = et0_7d = None
    if not isinstance(meteo_res, Exception) and meteo_res.status_code == 200:
        mj = meteo_res.json()
        cur = mj.get("current", {})
        daily = mj.get("daily", {})
        soil_temp = cur.get("soil_temperature_0cm")
        if cur.get("soil_moisture_0_to_1cm") is not None:
            moisture_0_1 = round(cur["soil_moisture_0_to_1cm"] * 100, 1)
        if cur.get("soil_moisture_1_to_3cm") is not None:
            moisture_1_3 = round(cur["soil_moisture_1_to_3cm"] * 100, 1)
        if cur.get("soil_moisture_3_to_9cm") is not None:
            moisture_3_9 = round(cur["soil_moisture_3_to_9cm"] * 100, 1)
        rains = [x for x in (daily.get("precipitation_sum") or []) if x is not None]
        et0s = [x for x in (daily.get("et0_fao_evapotranspiration") or []) if x is not None]
        if rains:
            rain_7d = round(sum(rains), 1)
        if et0s:
            et0_7d = round(sum(et0s), 1)

    ph = oc_pct = nitrogen_gkg = clay_pct = sand_pct = silt_pct = None
    if not isinstance(sg_res, Exception) and sg_res.status_code == 200:
        layers = sg_res.json().get("properties", {}).get("layers", [])
        vals = {}
        for layer in layers:
            name = layer.get("name")
            depths = layer.get("depths") or []
            if depths:
                mean_val = depths[0].get("values", {}).get("mean")
                if mean_val is not None:
                    vals[name] = mean_val
        if "phh2o" in vals:
            ph = round(vals["phh2o"] / 10.0, 2)
        if "soc" in vals:
            # SoilGrids soc is dg/kg; convert to % (divide by 100)
            oc_pct = round(vals["soc"] / 100.0, 2)
        if "nitrogen" in vals:
            # SoilGrids nitrogen is cg/kg; convert to g/kg (divide by 100)
            nitrogen_gkg = round(vals["nitrogen"] / 100.0, 2)
        if "clay" in vals:
            clay_pct = round(vals["clay"] / 10.0, 1)
        if "sand" in vals:
            sand_pct = round(vals["sand"] / 10.0, 1)
        if "silt" in vals:
            silt_pct = round(vals["silt"] / 10.0, 1)

    texture = _classify_texture(clay_pct, sand_pct, silt_pct)
    advisories = _derive_soil_advisory(ph, oc_pct, moisture_0_1, rain_7d)

    payload = {
        "lat": lat,
        "lng": lng,
        "soilgrids": {
            "available": ph is not None or clay_pct is not None,
            "ph": ph,
            "organic_carbon_pct": oc_pct,
            "nitrogen_g_per_kg": nitrogen_gkg,
            "clay_pct": clay_pct,
            "sand_pct": sand_pct,
            "silt_pct": silt_pct,
            "texture": texture,
        },
        "irrigation_weather": {
            "soil_temp_c": soil_temp,
            "moisture_0_1cm_pct": moisture_0_1,
            "moisture_1_3cm_pct": moisture_1_3,
            "moisture_3_9cm_pct": moisture_3_9,
            "rainfall_next_7d_mm": rain_7d,
            "evapotranspiration_next_7d_mm": et0_7d,
        },
        "advisories": advisories,
        "gov_portals": GOV_LAND_PORTALS,
    }
    api_cache.set(cache_key, payload, ttl_seconds=1800)
    return payload
