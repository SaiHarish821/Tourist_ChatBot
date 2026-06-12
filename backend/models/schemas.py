"""
models/schemas.py – request / response shapes
"""
from typing import Optional, List, Any, Dict
from pydantic import BaseModel


class ChatRequest(BaseModel):
    conversation_id: Optional[str] = None
    message: str


class Coordinates(BaseModel):
    lat: float
    lng: float


class PlaceMarker(BaseModel):
    name: str
    lat: float
    lng: float
    type: Optional[str] = "attraction"
    description: Optional[str] = None
    rating: Optional[float] = None
    address: Optional[str] = None
    photo_url: Optional[str] = None


class RouteInfo(BaseModel):
    origin: Optional[str] = None
    destination: Optional[str] = None
    waypoints: Optional[List[str]] = []
    mode: Optional[str] = "driving"


class MapPreview(BaseModel):
    center: Coordinates
    zoom: int = 13
    markers: List[PlaceMarker] = []
    route: Optional[RouteInfo] = None
    map_type: str = "roadmap"


class BookingInfo(BaseModel):
    destination_search: Optional[str] = None
    hotel_area: Optional[str] = None
    nearest_airport: Optional[str] = None
    nearest_railway: Optional[str] = None


class PlaceCard(BaseModel):
    name: str
    category: str
    description: str
    lat: Optional[float] = None
    lng: Optional[float] = None
    rating: Optional[float] = None
    best_time: Optional[str] = None
    entry_fee: Optional[str] = None
    tips: Optional[str] = None
    address: Optional[str] = None
    duration_suggested: Optional[str] = None
    highlights: Optional[List[str]] = []
    day: Optional[int] = None
    slot_index: Optional[int] = None


class TravelSuggestion(BaseModel):
    icon: str
    label: str
    prompt: str


class ChatResponse(BaseModel):
    conversation_id: str
    message: str
    places: List[PlaceCard] = []
    map_preview: Optional[MapPreview] = None
    intent: Optional[str] = None
    itinerary: Optional[Dict[str, Any]] = None
    booking: Optional[BookingInfo] = None
    quick_facts: Optional[Dict[str, Any]] = None
    travel_suggestions: List[TravelSuggestion] = []
    # ── New features ──────────────────────────────────────────────
    weather: Optional[Dict[str, Any]] = None
    budget: Optional[Dict[str, Any]] = None
    comparison: Optional[Dict[str, Any]] = None


class ConversationSummary(BaseModel):
    id: str
    title: str
    created_at: str