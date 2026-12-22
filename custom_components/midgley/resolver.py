"""Client-side spatial location & ZIP code resolver for Midgley integration.

Hub coordinates, regions, radii and ZIP prefixes mirror midgley's
src/zip_geocoding.py (CALIBRATION_HUBS / ZIP_METRO_PREFIX_MAP). Do not invent
values here: copy them from upstream when hubs change.
"""
from __future__ import annotations

import math
from typing import Dict, Any, Optional

from .const import LEGACY_LOCALE_ALIASES

CALIBRATION_HUBS: Dict[str, Dict[str, Any]] = {
    "tulsa": {
        "name": "Tulsa Metro Area, OK",
        "region_id": "Tulsa_OK",
        "lat": 36.1540, "lon": -95.9928,
        "state": "OK", "padd": "PADD 2", "padd_name": "Midwest",
        "state_tax": 0.190, "max_radius_miles": 150.0
    },
    "cincinnati": {
        "name": "Cincinnati Tri-State Hub, OH/KY/IN",
        "region_id": "Cincinnati_OH",
        "lat": 39.1031, "lon": -84.5120,
        "state": "OH", "padd": "PADD 2", "padd_name": "Midwest",
        "state_tax": 0.385, "max_radius_miles": 150.0
    },
    "newark": {
        "name": "Newark Metro Area, NJ / NY Harbor",
        "region_id": "Newark_DE",
        "lat": 39.5743, "lon": -75.5908,
        "state": "NJ", "padd": "PADD 1B", "padd_name": "Central Atlantic",
        "state_tax": 0.423, "max_radius_miles": 150.0
    },
    "oakland": {
        "name": "Oakland / East Bay, CA",
        "region_id": "Oakland_CA",
        "lat": 37.8044, "lon": -122.2712,
        "state": "CA", "padd": "PADD 5", "padd_name": "West Coast",
        "state_tax": 0.596, "max_radius_miles": 75.0
    },
    "bayarea": {
        "name": "San Francisco Bay Area, CA",
        "region_id": "BayArea_CA",
        "lat": 37.7749, "lon": -122.4194,
        "state": "CA", "padd": "PADD 5", "padd_name": "West Coast",
        "state_tax": 0.596, "max_radius_miles": 100.0
    },
    "charlotte": {
        "name": "Charlotte Metro Area, NC",
        "region_id": "Charlotte_NC",
        "lat": 35.2271, "lon": -80.8431,
        "state": "NC", "padd": "PADD 1C", "padd_name": "Lower Atlantic",
        "state_tax": 0.404, "max_radius_miles": 120.0
    },
    "port_st_lucie": {
        "name": "Port St. Lucie / Treasure Coast, FL",
        "region_id": "Port_St_Lucie_FL",
        "lat": 27.2730, "lon": -80.3582,
        "state": "FL", "padd": "PADD 1C", "padd_name": "Lower Atlantic",
        "state_tax": 0.362, "max_radius_miles": 120.0
    },
    # Hubs below added in 0.3.0; values copied from midgley src/zip_geocoding.py
    # CALIBRATION_HUBS (coordinates also match src/locations/specs.py).
    "chicago": {
        "name": "Greater Chicago Metro Hub, IL/IN",
        "region_id": "Chicago_IL",
        "lat": 41.8781, "lon": -87.6298,
        "state": "IL", "padd": "PADD 2", "padd_name": "Midwest",
        "state_tax": 0.470, "max_radius_miles": 100.0
    },
    "houston": {
        "name": "Houston & USGC Refining Hub, TX",
        "region_id": "Houston_TX",
        "lat": 29.7604, "lon": -95.3698,
        "state": "TX", "padd": "PADD 3", "padd_name": "Gulf Coast",
        "state_tax": 0.200, "max_radius_miles": 120.0
    },
    "los_angeles": {
        "name": "Los Angeles Basin & South Coast Hub, CA",
        "region_id": "Los_Angeles_CA",
        "lat": 34.0522, "lon": -118.2437,
        "state": "CA", "padd": "PADD 5", "padd_name": "West Coast",
        "state_tax": 0.596, "max_radius_miles": 100.0
    },
    "denver": {
        "name": "Denver Metro & Rocky Mountain Hub, CO",
        "region_id": "Denver_CO",
        "lat": 39.7392, "lon": -104.9903,
        "state": "CO", "padd": "PADD 4", "padd_name": "Rocky Mountain",
        "state_tax": 0.280, "max_radius_miles": 120.0
    },
    "new_york": {
        "name": "New York Metro & State Hub, NY",
        "region_id": "New_York_NY",
        "lat": 40.7128, "lon": -74.0060,
        "state": "NY", "padd": "PADD 1B", "padd_name": "Central Atlantic",
        "state_tax": 0.472, "max_radius_miles": 120.0
    },
}

# Retired hub centroids. Coordinates that used to resolve to one of these now
# resolve to the hub that absorbed it (midgley 0.8.6 folded Greenville into
# Charlotte). Centroid and radius are the old Greenville hub's.
LEGACY_HUB_CENTROIDS: Dict[str, Dict[str, Any]] = {
    "greenville": {
        "alias_of": "charlotte",
        "lat": 35.6127, "lon": -77.3664,
        "max_radius_miles": 120.0
    },
}

ZIP_METRO_PREFIX_MAP: Dict[str, str] = {
    "740": "tulsa", "741": "tulsa", "742": "tulsa", "743": "tulsa",
    "197": "newark", "198": "newark", "199": "newark",
    "450": "cincinnati", "451": "cincinnati", "452": "cincinnati",
    # 278/279 were the Greenville hub; folded into Charlotte (midgley 0.8.6).
    "278": "charlotte", "279": "charlotte",
    "280": "charlotte", "281": "charlotte", "282": "charlotte",
    "945": "oakland", "946": "oakland",
    "349": "port_st_lucie",
    "940": "bayarea", "941": "bayarea", "942": "bayarea", "943": "bayarea", "944": "bayarea",
    # Prefixes below added in 0.3.0; copied from midgley src/zip_geocoding.py.
    "600": "chicago", "601": "chicago", "602": "chicago", "603": "chicago", "604": "chicago",
    "605": "chicago", "606": "chicago", "607": "chicago", "608": "chicago",
    "463": "chicago", "464": "chicago",
    "770": "houston", "772": "houston", "773": "houston", "774": "houston", "775": "houston",
    "776": "houston", "777": "houston",
    "900": "los_angeles", "901": "los_angeles", "902": "los_angeles", "903": "los_angeles",
    "904": "los_angeles", "905": "los_angeles", "906": "los_angeles", "907": "los_angeles",
    "908": "los_angeles", "910": "los_angeles", "911": "los_angeles", "912": "los_angeles",
    "913": "los_angeles", "914": "los_angeles", "915": "los_angeles", "916": "los_angeles",
    "917": "los_angeles", "918": "los_angeles", "926": "los_angeles", "927": "los_angeles",
    "928": "los_angeles",
    "800": "denver", "801": "denver", "802": "denver", "803": "denver", "804": "denver",
    "805": "denver", "806": "denver",
    **{f"{i:03d}": "new_york" for i in range(100, 150)},
}


def normalize_locale(locale: Optional[str]) -> str:
    """Map a stored or user-supplied locale onto a current hub code."""
    if not locale:
        return "national"
    key = str(locale).strip().lower()
    return LEGACY_LOCALE_ALIASES.get(key, key)


def haversine_miles(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance between two GPS coordinates in statute miles."""
    r_miles = 3958.8
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi, dlam = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    return r_miles * 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def resolve_coordinates(lat: float, lon: float) -> Dict[str, Any]:
    """Resolve GPS coordinates to closest refining hub."""
    try:
        f_lat, f_lon = float(lat), float(lon)
    except (ValueError, TypeError):
        return {"locale_code": "national", "name": "National Wholesale", "distance_miles": None}

    best_key = "national"
    best_dist = float("inf")
    best_radius = 120.0
    legacy_hub: Optional[str] = None

    for key, meta in CALIBRATION_HUBS.items():
        dist = haversine_miles(f_lat, f_lon, meta["lat"], meta["lon"])
        if dist < best_dist:
            best_dist, best_key = dist, key
            best_radius = meta.get("max_radius_miles", 120.0)
            legacy_hub = None

    for key, meta in LEGACY_HUB_CENTROIDS.items():
        dist = haversine_miles(f_lat, f_lon, meta["lat"], meta["lon"])
        if dist < best_dist:
            best_dist, best_key = dist, meta["alias_of"]
            best_radius = meta.get("max_radius_miles", 120.0)
            legacy_hub = key

    best_meta = CALIBRATION_HUBS.get(best_key)
    if best_meta:
        is_metro = best_dist <= best_radius
        # Report the distance to the hub that actually serves the location.
        distance = haversine_miles(f_lat, f_lon, best_meta["lat"], best_meta["lon"])
        result = {
            "locale_code": best_key,
            "region_id": best_meta["region_id"],
            "name": best_meta["name"],
            "distance_miles": round(distance, 1),
            "is_metro_cluster_hit": is_metro,
            "padd_region": best_meta["padd"],
            "state": best_meta["state"]
        }
        if legacy_hub:
            result["legacy_hub"] = legacy_hub
        return result
    return {"locale_code": "national", "name": "National Wholesale", "distance_miles": None}


def resolve_zip(zip_code: str) -> Dict[str, Any]:
    """Resolve 5-digit US ZIP code to matching metro hub."""
    clean = str(zip_code).strip().split("-")[0].zfill(5)[:5]
    prefix = clean[:3]
    if prefix in ZIP_METRO_PREFIX_MAP:
        loc = ZIP_METRO_PREFIX_MAP[prefix]
        meta = CALIBRATION_HUBS.get(loc, {})
        return {
            "locale_code": loc,
            "region_id": meta.get("region_id", loc.capitalize()),
            "name": meta.get("name", loc.capitalize()),
            "is_metro_cluster_hit": True,
            "zip_code": clean
        }
    return {"locale_code": "national", "name": f"US Average (Zip {clean})", "is_metro_cluster_hit": False, "zip_code": clean}
