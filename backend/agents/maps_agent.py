"""
agents/maps_agent.py – enriches place data with Google Maps coordinates
"""
import asyncio
import logging
from typing import Any, Dict, List, Optional

from backend.utils.maps import geocode, text_search

logger = logging.getLogger(__name__)


async def _resolve_place(place: Dict[str, Any], location_hint: str) -> Dict[str, Any]:
    """Attach lat/lng to a place dict using the most specific query possible."""
    if place.get("lat") and place.get("lng"):
        return place  # already has coords

    name = place.get("name", "").strip()
    address = place.get("address", "").strip()

    # Build query from most specific to least specific:
    # 1. "RK Beach, Visakhapatnam, Andhra Pradesh" (name + full address)
    # 2. "RK Beach Visakhapatnam" (name + location_hint)
    # 3. "RK Beach" (bare name — last resort)
    if address:
        query = f"{name}, {address}" if name not in address else address
    elif location_hint:
        query = f"{name}, {location_hint}"
    else:
        query = name

    # First try text search (richer results)
    results = await text_search(query)
    if results:
        best = results[0]
        place["lat"] = best["lat"]
        place["lng"] = best["lng"]
        if not place.get("address") and best.get("address"):
            place["address"] = best["address"]
        if not place.get("rating") and best.get("rating"):
            place["rating"] = best["rating"]
        logger.debug(f"Geocoded '{name}' → ({best['lat']:.4f}, {best['lng']:.4f}) via text_search")
        return place

    # Fallback to geocode API
    coords = await geocode(query)
    if coords:
        place["lat"] = coords["lat"]
        place["lng"] = coords["lng"]
        logger.debug(f"Geocoded '{name}' → ({coords['lat']:.4f}, {coords['lng']:.4f}) via geocode")

    return place


async def run_maps_agent(
    places: List[Dict[str, Any]],
    location_query: str,
    place_names: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Geocode all places and compute map centre + markers.
    Returns a map_preview dict ready for the API response.
    """
    if not places:
        center_coords = await geocode(location_query) if location_query else None
        return {
            "center": center_coords or {"lat": 13.0827, "lng": 80.2707},
            "zoom": 12,
            "markers": [],
            "route": None,
            "map_type": "roadmap",
        }

    # Geocode all places concurrently
    enriched = await asyncio.gather(
        *[_resolve_place(p.copy(), location_query) for p in places]
    )

    # Build markers from enriched places
    markers = []
    lats, lngs = [], []
    for p in enriched:
        if p.get("lat") and p.get("lng"):
            markers.append({
                "name": p["name"],
                "lat": p["lat"],
                "lng": p["lng"],
                "type": p.get("category", "attraction"),
                "description": p.get("description", ""),
                "rating": p.get("rating"),
                "address": p.get("address", ""),
            })
            lats.append(p["lat"])
            lngs.append(p["lng"])

    logger.info(f"Maps agent: {len(markers)}/{len(places)} places geocoded for '{location_query}'")

    # Compute bounding-box centre
    if lats and lngs:
        center = {
            "lat": (min(lats) + max(lats)) / 2,
            "lng": (min(lngs) + max(lngs)) / 2,
        }
        spread = max(max(lats) - min(lats), max(lngs) - min(lngs))
        zoom = 14 if spread < 0.05 else 13 if spread < 0.2 else 11 if spread < 1 else 9
    else:
        # Fallback: geocode the destination directly
        center = await geocode(location_query) if location_query else None
        center = center or {"lat": 13.0827, "lng": 80.2707}
        zoom = 12

    return {
        "center": center,
        "zoom": zoom,
        "markers": markers,
        "route": None,
        "map_type": "roadmap",
    }
