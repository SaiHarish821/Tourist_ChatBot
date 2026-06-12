"""
utils/maps.py – Google Maps API helpers (geocode, places, directions)
"""
import asyncio
import logging
from typing import Optional, List, Dict, Any
import httpx

from backend.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

GMAPS_BASE = "https://maps.googleapis.com/maps/api"


async def geocode(address: str) -> Optional[Dict[str, float]]:
    """Return {lat, lng} for a place name."""
    if not settings.google_maps_api_key:
        return None
    url = f"{GMAPS_BASE}/geocode/json"
    params = {"address": address, "key": settings.google_maps_api_key}
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            r = await client.get(url, params=params)
            data = r.json()
            if data.get("status") == "OK":
                loc = data["results"][0]["geometry"]["location"]
                return {"lat": loc["lat"], "lng": loc["lng"]}
        except Exception as e:
            logger.warning(f"Geocode error: {e}")
    return None


async def geocode_multiple(places: List[str]) -> List[Dict[str, Any]]:
    """Geocode a list of place names concurrently."""
    tasks = [geocode(p) for p in places]
    results = await asyncio.gather(*tasks)
    enriched = []
    for name, coords in zip(places, results):
        enriched.append({"name": name, "coords": coords})
    return enriched


async def nearby_places(
    lat: float,
    lng: float,
    radius: int = 3000,
    place_type: str = "tourist_attraction",
) -> List[Dict[str, Any]]:
    """Google Places Nearby Search."""
    if not settings.google_maps_api_key:
        return []
    url = f"{GMAPS_BASE}/place/nearbysearch/json"
    params = {
        "location": f"{lat},{lng}",
        "radius": radius,
        "type": place_type,
        "key": settings.google_maps_api_key,
    }
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            r = await client.get(url, params=params)
            data = r.json()
            places = []
            for p in data.get("results", [])[:8]:
                places.append(
                    {
                        "name": p.get("name"),
                        "lat": p["geometry"]["location"]["lat"],
                        "lng": p["geometry"]["location"]["lng"],
                        "rating": p.get("rating"),
                        "types": p.get("types", []),
                        "address": p.get("vicinity", ""),
                        "place_id": p.get("place_id"),
                    }
                )
            return places
        except Exception as e:
            logger.warning(f"Nearby places error: {e}")
    return []


async def text_search(query: str) -> List[Dict[str, Any]]:
    """Google Places Text Search."""
    if not settings.google_maps_api_key:
        return []
    url = f"{GMAPS_BASE}/place/textsearch/json"
    params = {"query": query, "key": settings.google_maps_api_key}
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            r = await client.get(url, params=params)
            data = r.json()
            results = []
            for p in data.get("results", [])[:6]:
                results.append(
                    {
                        "name": p.get("name"),
                        "lat": p["geometry"]["location"]["lat"],
                        "lng": p["geometry"]["location"]["lng"],
                        "rating": p.get("rating"),
                        "address": p.get("formatted_address", ""),
                        "types": p.get("types", []),
                        "place_id": p.get("place_id"),
                    }
                )
            return results
        except Exception as e:
            logger.warning(f"Text search error: {e}")
    return []
