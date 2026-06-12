"""
agents/nearby_agent.py – discovers nearby places via Google Places API
"""
import logging
from typing import Any, Dict, List, Optional

from backend.utils.maps import geocode, nearby_places

logger = logging.getLogger(__name__)

CATEGORY_TO_TYPE = {
    "restaurant": "restaurant",
    "food": "restaurant",
    "eat": "restaurant",
    "hotel": "lodging",
    "stay": "lodging",
    "accommodation": "lodging",
    "beach": "natural_feature",
    "park": "park",
    "museum": "museum",
    "temple": "place_of_worship",
    "church": "place_of_worship",
    "mosque": "place_of_worship",
    "shopping": "shopping_mall",
    "mall": "shopping_mall",
    "atm": "atm",
    "hospital": "hospital",
    "pharmacy": "pharmacy",
}


def _infer_place_type(query: str) -> str:
    q = query.lower()
    for kw, t in CATEGORY_TO_TYPE.items():
        if kw in q:
            return t
    return "tourist_attraction"


async def run_nearby_agent(
    query: str,
    anchor_location: str,
    radius_m: int = 4000,
) -> Dict[str, Any]:
    """
    Find real nearby places around anchor_location using Google Places API.
    Returns enriched places + a compact map_preview overlay.
    """
    place_type = _infer_place_type(query)

    coords = await geocode(anchor_location)
    if not coords:
        logger.warning(f"Could not geocode anchor: {anchor_location}")
        return {"nearby_places": [], "anchor_coords": None}

    lat, lng = coords["lat"], coords["lng"]

    raw = await nearby_places(lat, lng, radius=radius_m, place_type=place_type)

    places = []
    for p in raw:
        places.append(
            {
                "name": p["name"],
                "category": place_type.replace("_", " ").title(),
                "lat": p["lat"],
                "lng": p["lng"],
                "rating": p.get("rating"),
                "address": p.get("address", ""),
                "description": f"Located near {anchor_location}. "
                + ("Rated " + str(p["rating"]) + "/5." if p.get("rating") else ""),
            }
        )

    return {
        "nearby_places": places,
        "anchor_coords": {"lat": lat, "lng": lng},
        "place_type": place_type,
    }
