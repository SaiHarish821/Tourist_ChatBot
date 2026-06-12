"""
agents/graph.py – LangGraph multi-agent orchestration
"""
import logging
from typing import Any, Dict, List, Optional, TypedDict

from langgraph.graph import StateGraph, END

from backend.agents.tourist_agent import run_tourist_agent
from backend.agents.maps_agent import run_maps_agent
from backend.agents.nearby_agent import run_nearby_agent
from backend.agents.itinerary_agent import run_itinerary_agent
from backend.agents.weather_agent import run_weather_agent
from backend.agents.budget_agent import run_budget_agent
from backend.agents.compare_agent import run_compare_agent, _extract_destinations

logger = logging.getLogger(__name__)


# ─── State schema ──────────────────────────────────────────────────────────────

class TouristState(TypedDict):
    user_message: str
    conversation_history: List[Dict[str, str]]
    intent: str
    tourist_result: Optional[Dict]
    nearby_result: Optional[Dict]
    itinerary_result: Optional[Dict]
    map_preview: Optional[Dict]
    final_message: str
    places: List[Dict]
    itinerary: Optional[Dict]
    booking: Optional[Dict]
    quick_facts: Optional[Dict]
    travel_suggestions: List[Dict]
    # ── New feature fields ──────────────────────────────────────────
    weather_data: Optional[Dict]   # real-time weather data  (avoid clash with "weather" node name)
    budget_data: Optional[Dict]    # budget breakdown        (avoid clash with "budget" node name)
    comparison: Optional[Dict]     # destination comparison


# ─── Intent classifier ─────────────────────────────────────────────────────────

def classify_intent(state: TouristState) -> TouristState:
    import re
    msg = state["user_message"].lower()

    # ── Compare intent ──────────────────────────────────────────────────
    compare_kw = [" vs ", " versus ", "compare ", "difference between ",
                  "which is better", "better between", "should i go to", "which one should"]
    if any(k in msg for k in compare_kw):
        a, b = _extract_destinations(state["user_message"])
        if a and b:
            return {**state, "intent": "compare"}

    # ── Weather intent ──────────────────────────────────────────────────
    weather_kw = ["weather", "climate", "temperature", "rain", "monsoon", "forecast",
                  "will it rain", "is it hot", "is it cold", "best time to visit",
                  "what is the weather", "how is the weather"]
    if any(k in msg for k in weather_kw):
        return {**state, "intent": "weather"}

    # ── Budget intent ───────────────────────────────────────────────────
    budget_kw = ["budget", "how much", "cost", "expense", "spend",
                 "cheap", "affordable", "money needed", "budget for", "trip cost",
                 "total cost", "estimate cost", "daily expense"]
    if any(k in msg for k in budget_kw):
        return {**state, "intent": "budget"}

    # ── Nearby intent (highest specificity — check next) ──────────────
    nearby_kw = ["nearby", "near ", "close to", "around ", "within ", "next to",
                 "places near", "hotels near", "restaurants near", "things near"]
    if any(k in msg for k in nearby_kw):
        return {**state, "intent": "nearby"}

    # ── Itinerary intent ────────────────────────────────────────────────

    # Signal 0: Day-N follow-up questions — "day 2", "day 3", "second day", etc.
    # These are follow-ups on an existing itinerary; route to itinerary agent so
    # conversation history is used and the timeline UI is rendered correctly.
    day_followup_patterns = [
        r"\bday\s+\d+\b",                                      # "day 2", "day 4"
        r"\b(second|third|fourth|fifth|sixth|seventh)\s+day\b", # "second day"
        r"\bday\s+(one|two|three|four|five|six|seven)\b",       # "day three"
    ]
    if any(re.search(p, msg) for p in day_followup_patterns):
        return {**state, "intent": "itinerary"}

    # Signal 1: explicit itinerary/schedule words (plain substring — no regex patterns here)
    itinerary_plain_kw = [
        "itinerary", "itineary", "itienary",        # common typos
        "day trip", "day plan", "day by day",
        "trip plan", "tour plan", "travel plan",
        "trip schedule", "tour schedule",
        "how to spend", "how many days",
        "route plan", "route for",
        "detailed plan", "full plan", "complete plan",
    ]
    if any(k in msg for k in itinerary_plain_kw):
        return {**state, "intent": "itinerary"}

    # Signal 1b: regex-based plan patterns ("suggest me a plan", "give me a plan")
    itinerary_regex_kw = [
        r"\b(suggest|give|create|make|build|show)\b.{0,20}\bplan\b",
        r"\bplan\b.{0,20}\b(trip|tour|visit|travel|journey|itinerary)\b",
    ]
    if any(re.search(p, msg) for p in itinerary_regex_kw):
        return {**state, "intent": "itinerary"}

    # Signal 2: day/night/week count anywhere in the message (word-boundary anchored)
    has_duration = bool(re.search(
        r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s*"
        r"(day|days|night|nights|week|weeks)\b",
        msg
    ))
    # Signal 3: travel-action verb
    has_travel_action = bool(re.search(
        r"\b(plan|planning|visit|visiting|go|going|travel|travelling|traveling|"
        r"trip|tour|explore|exploring|want to|i want|suggest|suggest me|"
        r"recommend|give me|show me|help me)\b",
        msg
    ))
    # Signal 4: "from X to Y" journey pattern — word-boundary anchored
    has_journey = bool(re.search(r"\bfrom\b.{2,30}\bto\b", msg))

    # Duration + any travel signal → itinerary
    if has_duration and (has_travel_action or has_journey):
        return {**state, "intent": "itinerary"}

    # Journey pattern alone is strong enough
    if has_journey and has_travel_action:
        return {**state, "intent": "itinerary"}

    # Signal 5: "plan" as a verb (not noun like "floor plan")
    if re.search(r"\b(plan|planning)\b.{0,40}\b(trip|tour|visit|travel|journey)\b", msg):
        return {**state, "intent": "itinerary"}
    if re.search(r"\b(trip|tour|travel|journey)\b.{0,40}\b(plan|planning|schedule)\b", msg):
        return {**state, "intent": "itinerary"}

    # ── Travel-info signals: place names, "to visit", tourist vocabulary ────
    travel_info_kw = [
        "tourist", "tourism", "sightseeing", "attraction", "places to visit",
        "things to do", "best places", "top places", "must visit", "must see",
        "historical", "heritage", "temple", "beach", "hill station", "waterfall",
        "national park", "monument", "palace", "fort", "museum", "viewpoint",
    ]
    if any(k in msg for k in travel_info_kw):
        return {**state, "intent": "tourist"}

    # ── Default: general assistant (theatres, services, any non-travel query) ──
    return {**state, "intent": "general"}


# ─── Agent nodes ───────────────────────────────────────────────────────────────

async def tourist_node(state: TouristState) -> TouristState:
    result = await run_tourist_agent(
        state["user_message"],
        state["conversation_history"],
    )
    return {**state, "tourist_result": result}


async def general_node(state: TouristState) -> TouristState:
    """Route any non-travel question through the general-purpose tourist_agent."""
    result = await run_tourist_agent(
        state["user_message"],
        state["conversation_history"],
    )
    return {**state, "tourist_result": result}


async def nearby_node(state: TouristState) -> TouristState:
    msg = state["user_message"]
    anchor = ""
    for turn in reversed(state["conversation_history"]):
        if turn["role"] == "assistant" and len(turn["content"]) > 10:
            anchor = turn["content"][:80]
            break

    import re
    m = re.search(r"near(?:by)?\s+(.+?)(?:\s+in\s+|\s+at\s+|$)", msg, re.I)
    if m:
        anchor = m.group(1).strip()
    if not anchor:
        anchor = "Chennai"

    nearby_data = await run_nearby_agent(msg, anchor_location=anchor)
    tourist = await run_tourist_agent(msg, state["conversation_history"])
    merged_places = tourist.get("places", []) + nearby_data.get("nearby_places", [])
    tourist["places"] = merged_places
    tourist["location_query"] = anchor

    return {
        **state,
        "tourist_result": tourist,
        "nearby_result": nearby_data,
    }


async def plan_node(state: TouristState) -> TouristState:
    result = await run_itinerary_agent(
        state["user_message"],
        state["conversation_history"],
    )
    return {**state, "itinerary_result": result}


async def weather_node(state: TouristState) -> TouristState:
    """Fetch real-time weather for the mentioned destination."""
    import re
    msg = state["user_message"]
    # Try to extract destination from message
    dest_match = re.search(
        r"(?:weather|climate|temperature|forecast)\s+(?:in|for|at|of)?\s*"
        r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)",
        msg, re.I
    )
    destination = dest_match.group(1).strip() if dest_match else ""

    # Also look for "in X" pattern
    if not destination:
        m2 = re.search(r"\bin\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)", msg, re.I)
        destination = m2.group(1).strip() if m2 else "Chennai"

    weather_data = await run_weather_agent(destination)
    # Build a minimal tourist result for maps
    tourist_result = {
        "message": f"Here is the current weather for **{destination}** and a 7-day forecast to help you plan your visit.",
        "places": [],
        "location_query": destination,
        "place_names_for_geocoding": [],
    }
    return {
        **state,
        "weather_data": weather_data,
        "tourist_result": tourist_result,
    }


async def budget_node(state: TouristState) -> TouristState:
    """Generate a trip budget breakdown for the destination."""
    import re
    msg = state["user_message"]

    # Stopwords that should never be treated as a destination
    _STOP = {"for", "in", "of", "to", "a", "an", "the", "my", "our", "your",
             "this", "that", "trip", "travel", "journey", "visit", "estimate",
             "what", "how", "much", "does", "it", "budget", "cost", "expense",
             "price", "spend", "days", "day", "nights", "night"}

    # City pattern: Title-Case word(s), word-boundary terminated
    _CITY = r"[A-Z][a-z]{1,}(?:\s+[A-Z][a-z]+)?"

    def _extract_dest(text: str) -> str:
        # Pass 1 – "from X to Y" → Y is always the destination
        m = re.search(rf"\bfrom\s+({_CITY})\s+to\s+({_CITY})\b", text)
        if m:
            return m.group(2).strip()

        # Pass 2 – "CityA to CityB" (no 'from') → B is the destination
        m = re.search(rf"\b({_CITY})\s+to\s+({_CITY})\b", text)
        if m:
            origin, dest = m.group(1).strip(), m.group(2).strip()
            if origin.lower() not in _STOP and dest.lower() not in _STOP:
                return dest

        # Pass 3 – explicit preposition + Title-Case city, not a stopword
        for m in re.finditer(rf"\b(?:to|in|for)\s+({_CITY})\b", text):
            candidate = m.group(1).strip()
            if candidate.lower() not in _STOP:
                return candidate

        # Pass 4 – any Title-Case word (3+ chars) not in stopwords
        for m in re.finditer(r"\b([A-Z][a-z]{2,}(?:\s+[A-Z][a-z]+)?)\b", text):
            candidate = m.group(1).strip()
            if candidate.lower() not in _STOP:
                return candidate

        return ""

    destination = _extract_dest(msg) or "Chennai"

    # Extract number of days
    day_m = re.search(r"(\d+)\s*(?:day|days|night|nights)", msg, re.I)
    num_days = int(day_m.group(1)) if day_m else 3

    budget_data = await run_budget_agent(
        destination, num_days,
        conversation_history=state["conversation_history"]
    )
    tourist_result = {
        "message": f"Here is a detailed budget breakdown for a **{num_days}-day trip to {destination}** across three spending tiers.",
        "places": [],
        "location_query": destination,
        "place_names_for_geocoding": [],
        "booking": {"destination_search": destination},
    }
    return {
        **state,
        "budget_data": budget_data,
        "tourist_result": tourist_result,
    }


async def compare_node(state: TouristState) -> TouristState:
    """Run side-by-side destination comparison."""
    comparison = await run_compare_agent(state["user_message"])
    dest = ""
    if comparison:
        dest = comparison.get("dest_a", "")
    tourist_result = {
        "message": (
            f"Here is a detailed side-by-side comparison of "
            f"**{comparison.get('dest_a', 'Destination A')}** vs "
            f"**{comparison.get('dest_b', 'Destination B')}**."
            if comparison else "Could not compare those destinations."
        ),
        "places": [],
        "location_query": dest,
        "place_names_for_geocoding": [],
    }
    return {
        **state,
        "comparison": comparison,
        "tourist_result": tourist_result,
    }


# ─── Maps enrichment node ──────────────────────────────────────────────────────

async def maps_node(state: TouristState) -> TouristState:
    if state["intent"] == "itinerary" and state.get("itinerary_result"):
        source = state["itinerary_result"]
    elif state.get("tourist_result"):
        source = state["tourist_result"]
    else:
        source = {}

    places = source.get("places", [])
    location_query = source.get("location_query", "") or source.get("itinerary", {}).get("destination", "")
    place_names = source.get("place_names_for_geocoding", [])

    map_preview = await run_maps_agent(places, location_query, place_names)

    # Back-fill lat/lng onto places from geocoded markers
    marker_lookup = {m["name"].lower(): m for m in map_preview.get("markers", [])}
    for p in places:
        key = p.get("name", "").lower()
        if key in marker_lookup and not p.get("lat"):
            p["lat"] = marker_lookup[key]["lat"]
            p["lng"] = marker_lookup[key]["lng"]

    return {**state, "map_preview": map_preview}


# ─── Merge node ────────────────────────────────────────────────────────────────

def merge_node(state: TouristState) -> TouristState:
    intent = state.get("intent", "tourist")

    if intent == "itinerary" and state.get("itinerary_result"):
        source = state["itinerary_result"]
        itinerary_data = source.get("itinerary")
        booking_data = source.get("booking")
        quick_facts = None
    elif intent in ("weather", "budget", "compare") and state.get("tourist_result"):
        source = state["tourist_result"]
        itinerary_data = None
        booking_data = source.get("booking")
        quick_facts = None
    elif state.get("tourist_result"):
        source = state["tourist_result"]
        itinerary_data = None
        booking_data = source.get("booking")
        quick_facts = source.get("quick_facts")
    else:
        source = {"message": "I can help you discover amazing places!", "places": []}
        itinerary_data = None
        booking_data = None
        quick_facts = None

    return {
        **state,
        "final_message": source.get("message", ""),
        "places": source.get("places", []),
        "itinerary": itinerary_data,
        "booking": booking_data,
        "quick_facts": quick_facts,
    }


# ─── Routing ───────────────────────────────────────────────────────────────────

def route_intent(state: TouristState) -> str:
    return state["intent"]


# ─── Travel suggestions generator ─────────────────────────────────────────────

def _build_suggestions(intent: str, destination: str, num_days: int = 0) -> list:
    """
    Return contextual next-step suggestion chips based on what the user just did.
    Each suggestion has: icon, label, prompt (the message sent when tapped).
    """
    dest = destination or "this destination"

    if intent == "tourist":
        # User just explored a place → nudge toward planning
        return [
            {"icon": "🗓️", "label": "Plan a trip",        "prompt": f"Create a {num_days or 3}-day itinerary for {dest}"},
            {"icon": "🏨", "label": "Find hotels",         "prompt": f"Best hotels to stay in {dest}"},
            {"icon": "🍽️", "label": "Local food guide",   "prompt": f"Best local food and restaurants in {dest}"},
            {"icon": "🚆", "label": "How to reach",        "prompt": f"How to reach {dest} from major cities"},
            {"icon": "💰", "label": "Budget estimate",     "prompt": f"What is the budget needed for a 3-day trip to {dest}"},
            {"icon": "📅", "label": "Best time to visit",  "prompt": f"What is the best time to visit {dest}"},
        ]

    if intent == "itinerary":
        # User has an itinerary → help them execute it
        return [
            {"icon": "🏨", "label": "Book hotels",         "prompt": f"Best hotels to stay in {dest} for my trip"},
            {"icon": "✈️", "label": "Flight & transport",  "prompt": f"How to reach {dest} — flights, trains and buses"},
            {"icon": "🎒", "label": "Packing list",        "prompt": f"What to pack for a trip to {dest}"},
            {"icon": "💰", "label": "Detailed budget",     "prompt": f"Give me a detailed budget breakdown for my {dest} trip"},
            {"icon": "🍽️", "label": "Food guide",         "prompt": f"Must-try local food and best restaurants in {dest}"},
            {"icon": "⚠️",  "label": "Travel tips",        "prompt": f"Important travel tips and safety advice for {dest}"},
        ]

    if intent == "nearby":
        # User searched nearby → help them go deeper
        return [
            {"icon": "🗓️", "label": "Day itinerary",      "prompt": f"Plan a one-day itinerary covering these places in {dest}"},
            {"icon": "🍽️", "label": "Nearby food",        "prompt": f"Best restaurants and street food near {dest}"},
            {"icon": "🚗",  "label": "Getting around",     "prompt": f"Best way to get around {dest} — cab, auto or bus"},
            {"icon": "🏨", "label": "Stay options",        "prompt": f"Best budget and mid-range hotels near {dest}"},
            {"icon": "📸", "label": "Photo spots",         "prompt": f"Best photography spots and viewpoints in {dest}"},
        ]

    if intent == "weather":
        return [
            {"icon": "🗓️", "label": "Plan a trip",      "prompt": f"Create a 3-day itinerary for {dest}"},
            {"icon": "💰", "label": "Budget estimate",   "prompt": f"What is the budget for a 3-day trip to {dest}"},
            {"icon": "🏨", "label": "Best hotels",       "prompt": f"Best hotels to stay in {dest}"},
            {"icon": "🍽️", "label": "Local food",       "prompt": f"Best local food and restaurants in {dest}"},
        ]

    if intent == "budget":
        return [
            {"icon": "🗓️", "label": "Plan itinerary",   "prompt": f"Create a 3-day itinerary for {dest}"},
            {"icon": "🌦️", "label": "Check weather",    "prompt": f"What is the weather in {dest}"},
            {"icon": "🏨", "label": "Budget hotels",     "prompt": f"Best budget hotels in {dest}"},
            {"icon": "🍽️", "label": "Cheap eats",       "prompt": f"Best budget restaurants and street food in {dest}"},
        ]

    if intent == "compare":
        return [
            {"icon": "🗓️", "label": "Plan a trip",      "prompt": f"Create a 3-day itinerary for {dest}"},
            {"icon": "💰", "label": "Budget compare",    "prompt": f"Compare travel budget for {dest}"},
            {"icon": "🌦️", "label": "Check weather",    "prompt": f"What is the weather in {dest}"},
            {"icon": "📍", "label": "Top places",        "prompt": f"Top tourist places in {dest}"},
        ]

    return []


def suggestions_node(state: TouristState) -> TouristState:
    """Generate contextual next-step suggestions after the main agent responds."""
    intent = state.get("intent", "tourist")

    # Resolve destination from whichever agent ran
    destination = ""
    if state.get("itinerary_result"):
        destination = (
            state["itinerary_result"].get("itinerary", {}).get("destination", "")
            or state["itinerary_result"].get("location_query", "")
        )
    if not destination and state.get("tourist_result"):
        destination = state["tourist_result"].get("location_query", "")

    # Try to extract destination from user message as fallback
    if not destination:
        import re
        m = re.search(
            r"(?:to|in|for|about|visit|near)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)",
            state["user_message"],
        )
        destination = m.group(1) if m else ""

    # Detect day count for smarter suggestions
    import re as _re
    day_m = _re.search(r"(\d+)\s*day", state["user_message"], _re.I)
    num_days = int(day_m.group(1)) if day_m else 0

    suggestions = _build_suggestions(intent, destination, num_days)
    return {**state, "travel_suggestions": suggestions}

# ─── Build graph ───────────────────────────────────────────────────────────────

def build_graph():
    g = StateGraph(TouristState)

    g.add_node("classify", classify_intent)
    g.add_node("tourist", tourist_node)
    g.add_node("general", general_node)
    g.add_node("nearby", nearby_node)
    g.add_node("plan", plan_node)
    g.add_node("weather", weather_node)
    g.add_node("budget", budget_node)
    g.add_node("compare", compare_node)
    g.add_node("maps", maps_node)
    g.add_node("merge", merge_node)
    g.add_node("suggestions", suggestions_node)

    g.set_entry_point("classify")

    g.add_conditional_edges(
        "classify",
        route_intent,
        {
            "tourist":   "tourist",
            "general":   "general",
            "nearby":    "nearby",
            "itinerary": "plan",
            "weather":   "weather",
            "budget":    "budget",
            "compare":   "compare",
        },
    )

    for agent in ("tourist", "general", "nearby", "plan", "weather", "budget", "compare"):
        g.add_edge(agent, "maps")

    g.add_edge("maps", "merge")
    g.add_edge("merge", "suggestions")
    g.add_edge("suggestions", END)

    return g.compile()


tourist_graph = build_graph()


async def run_graph(
    user_message: str,
    conversation_history: List[Dict[str, str]],
) -> Dict[str, Any]:
    """Entry-point used by the API route."""
    initial_state: TouristState = {
        "user_message": user_message,
        "conversation_history": conversation_history,
        "intent": "tourist",
        "tourist_result": None,
        "nearby_result": None,
        "itinerary_result": None,
        "map_preview": None,
        "final_message": "",
        "places": [],
        "itinerary": None,
        "booking": None,
        "quick_facts": None,
        "travel_suggestions": [],
        "weather_data": None,
        "budget_data": None,
        "comparison": None,
    }

    final_state = await tourist_graph.ainvoke(initial_state)

    return {
        "message": final_state["final_message"],
        "places": final_state["places"],
        "map_preview": final_state["map_preview"],
        "intent": final_state["intent"],
        "itinerary": final_state.get("itinerary"),
        "booking": final_state.get("booking"),
        "quick_facts": final_state.get("quick_facts"),
        "travel_suggestions": final_state.get("travel_suggestions", []),
        "weather": final_state.get("weather_data"),
        "budget": final_state.get("budget_data"),
        "comparison": final_state.get("comparison"),
    }