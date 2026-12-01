"""Plain Python tools used by the SettleIn agents.

ADK reads each function's name, type hints and docstring to build the tool
schema the model sees, so the docstrings below are written for the model.
"""

import math
import threading
import time

import requests

# M S Ramaiah Institute of Technology (OSM way 166365464, confirmed via Nominatim).
COLLEGE_LAT, COLLEGE_LON = 13.0309207, 77.5647436
USER_AGENT = "SettleIn-MSRIT-student-project/1.0 (educational, non-commercial)"
# Public Overpass servers are often busy; try the main one, then a mirror.
OVERPASS_URLS = ["https://overpass-api.de/api/interpreter",
                 "https://overpass.private.coffee/api/interpreter"]
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
BENGALURU_VIEWBOX = "77.35,13.25,77.85,12.75"  # lon1,lat1,lon2,lat2

# Friendly category -> list of OpenStreetMap tag filters (results are combined).
CATEGORY_TAGS = {
    "hospital": ['["amenity"="hospital"]', '["amenity"="clinic"]'],
    "pharmacy": ['["amenity"="pharmacy"]'],
    "grocery": ['["shop"="supermarket"]', '["shop"="convenience"]', '["shop"="greengrocer"]'],
    "restaurant": ['["amenity"="restaurant"]', '["amenity"="fast_food"]'],
    "cafe": ['["amenity"="cafe"]'],
    "atm": ['["amenity"="atm"]', '["amenity"="bank"]'],
    "bus_stop": ['["highway"="bus_stop"]'],
    "metro": ['["railway"="station"]["station"="subway"]'],
    "hostel": ['["tourism"="hostel"]'],
}

# ADK may run tool calls in parallel threads; these locks keep us to one request
# at a time per service, as Nominatim's and Overpass's usage policies expect.
_nominatim_lock, _overpass_lock = threading.Lock(), threading.Lock()
_last_nominatim_call = 0.0
_overpass_down_until = 0.0  # after an outage, fail fast for a minute instead of waiting again


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Straight-line distance between two coordinates in kilometres."""
    r = 6371.0
    dlat, dlon = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = (math.sin(dlat / 2) ** 2
         + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2)
    return 2 * r * math.asin(math.sqrt(a))


def _geocode(place: str) -> dict:
    """Look up a place inside Bengaluru with Nominatim (max 1 request/second)."""
    global _last_nominatim_call
    params = {"q": place, "format": "json", "limit": 1,
              "countrycodes": "in", "viewbox": BENGALURU_VIEWBOX, "bounded": 1}
    with _nominatim_lock:
        wait = 1.0 - (time.time() - _last_nominatim_call)
        if wait > 0:
            time.sleep(wait)
        try:
            resp = requests.get(NOMINATIM_URL, params=params,
                                headers={"User-Agent": USER_AGENT}, timeout=15)
        except requests.RequestException as e:
            return {"status": "error", "message": f"Could not reach Nominatim: {e.__class__.__name__}"}
        finally:
            _last_nominatim_call = time.time()
    if resp.status_code == 429:
        return {"status": "error", "message": "Nominatim rate limit hit. Try again in a minute."}
    if resp.status_code != 200:
        return {"status": "error", "message": f"Nominatim returned HTTP {resp.status_code}"}
    results = resp.json()
    if not results:
        return {"status": "not_found", "message": f"'{place}' was not found in Bengaluru on OpenStreetMap."}
    top = results[0]
    return {"status": "ok", "lat": float(top["lat"]), "lon": float(top["lon"]),
            "address": top["display_name"],
            "osm_link": f"https://www.openstreetmap.org/{top['osm_type']}/{top['osm_id']}"}


def find_nearby_places(category: str, radius_m: int = 1500, near: str = "") -> dict:
    """Find nearby essential places from OpenStreetMap, sorted by straight-line distance.

    Args:
        category: One of hospital, pharmacy, grocery, restaurant, cafe, atm,
            bus_stop, metro, hostel.
        radius_m: Search radius in metres (100 to 5000). Default 1500.
        near: Optional area or landmark in Bengaluru to search around
            (e.g. "Sanjaynagar"). Leave empty to search around MSRIT campus.

    Returns:
        A dict with "status" ("ok", "no_results" or "error") and, when ok, up to
        10 places with name, distance_km (straight-line), lat, lon and osm_link.
    """
    category = (category or "").strip().lower().replace(" ", "_")
    if category not in CATEGORY_TAGS:
        return {"status": "error", "message": f"Unsupported category '{category}'. "
                f"Use one of: {', '.join(CATEGORY_TAGS)}."}
    if not 100 <= radius_m <= 5000:
        return {"status": "error", "message": "radius_m must be between 100 and 5000."}

    lat, lon, centre = COLLEGE_LAT, COLLEGE_LON, "MSRIT campus"
    if near and near.strip():
        geo = _geocode(near.strip())
        if geo["status"] != "ok":
            return geo
        lat, lon, centre = geo["lat"], geo["lon"], geo["address"]

    filters = "".join(f"nwr{tag}(around:{radius_m},{lat},{lon});" for tag in CATEGORY_TAGS[category])
    query = f"[out:json][timeout:25];({filters});out center 60;"
    global _overpass_down_until
    with _overpass_lock:
        if time.time() < _overpass_down_until:
            return {"status": "error", "message": "OpenStreetMap Overpass API is unavailable right now. Try again in a minute."}
        resp, problem = None, ""
        for url in OVERPASS_URLS:
            try:
                resp = requests.post(url, data={"data": query}, headers={"User-Agent": USER_AGENT}, timeout=45)
            except requests.RequestException as e:
                resp, problem = None, e.__class__.__name__
                continue
            if resp.status_code < 500:
                break
            problem = f"HTTP {resp.status_code}"
        if resp is None or resp.status_code >= 500:
            _overpass_down_until = time.time() + 60
            return {"status": "error", "message": f"OpenStreetMap Overpass API is unavailable right now ({problem}). Try again later."}
    if resp.status_code == 429:
        return {"status": "error", "message": "OpenStreetMap Overpass rate limit hit. Try again in a minute."}
    if resp.status_code != 200:
        return {"status": "error", "message": f"Overpass API returned HTTP {resp.status_code}"}

    places = []
    for el in resp.json().get("elements", []):
        name = el.get("tags", {}).get("name")
        p_lat = el.get("lat", el.get("center", {}).get("lat"))
        p_lon = el.get("lon", el.get("center", {}).get("lon"))
        if not name or p_lat is None or p_lon is None:
            continue
        places.append({
            "name": name,
            "distance_km": round(_haversine_km(lat, lon, p_lat, p_lon), 2),
            "lat": p_lat,
            "lon": p_lon,
            "osm_link": f"https://www.openstreetmap.org/{el['type']}/{el['id']}",
        })
    if not places:
        return {"status": "no_results", "message": f"No named {category} found within {radius_m} m of {centre} on OpenStreetMap."}

    places.sort(key=lambda p: p["distance_km"])
    return {"status": "ok", "centre": centre, "category": category, "radius_m": radius_m,
            "total_found": len(places), "places": places[:10],
            "note": "Distances are straight-line, not road distance. OpenStreetMap data may be incomplete."}


def distance_from_college(place: str) -> dict:
    """Straight-line distance from MSRIT campus to a place in Bengaluru.

    Args:
        place: Area, street or landmark name in Bengaluru (e.g. "Sanjaynagar",
            "Yeshwanthpur metro station").

    Returns:
        A dict with "status" ("ok", "not_found" or "error") and, when ok, the
        resolved address, distance_km (straight-line, not road distance) and osm_link.
    """
    if not place or not place.strip():
        return {"status": "error", "message": "Please provide a place name."}
    geo = _geocode(place.strip())
    if geo["status"] != "ok":
        return geo
    km = _haversine_km(COLLEGE_LAT, COLLEGE_LON, geo["lat"], geo["lon"])
    return {"status": "ok", "place": place, "resolved_address": geo["address"],
            "distance_km": round(km, 2), "osm_link": geo["osm_link"],
            "note": "Straight-line distance; actual road distance and travel time will be longer."}


def estimate_monthly_budget(rent: float, food: float, transport: float,
                            other: float, monthly_allowance: float) -> dict:
    """Calculate a student's monthly expenses and check them against an allowance.

    All amounts are in Indian rupees per month. Use 0 for a category already
    included elsewhere (e.g. food = 0 if the PG rent includes meals).

    Args:
        rent: Monthly PG/hostel rent.
        food: Monthly food spend outside the PG.
        transport: Monthly transport spend (bus pass, metro, auto).
        other: Monthly spend on everything else (phone, laundry, personal).
        monthly_allowance: Total money available per month.

    Returns:
        A dict with total_expenses, surplus (negative means deficit),
        category shares as a percentage of total, and an affordable flag.
    """
    amounts = {"rent": rent, "food": food, "transport": transport, "other": other}
    for key, value in {**amounts, "monthly_allowance": monthly_allowance}.items():
        if value is None or value < 0:
            return {"status": "error", "message": f"{key} must be a non-negative number."}

    total = sum(amounts.values())
    surplus = monthly_allowance - total
    shares = {k: round(v / total * 100, 1) if total else 0.0 for k, v in amounts.items()}
    return {"status": "ok", "total_expenses": round(total, 2), "monthly_allowance": monthly_allowance,
            "surplus": round(surplus, 2), "affordable": surplus >= 0,
            "share_percent": shares}
