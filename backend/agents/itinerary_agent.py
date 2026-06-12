"""
agents/itinerary_agent.py – generates rich day-by-day trip plans with booking metadata
"""
import json
import logging
import re
from typing import Any, Dict, List, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from backend.utils.llm import get_llm

logger = logging.getLogger(__name__)


# ─── Duration extractor ──────────────────────────────────────────────────────

_WORD_TO_NUM = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "a": 1, "an": 1,
}

def _extract_num_days(text: str) -> Optional[int]:
    """
    Parse the number of days from a free-form user message.
    Handles:
      - "5 days", "5-day", "5day"
      - "three days", "a week", "one week", "2 weeks"
      - "5 nights" (nights ≈ days)
      - "weekend" → 2
      - bare number with no unit near trip keywords → treated as days
    Returns None if nothing found (caller picks a default).
    """
    t = text.lower().strip()

    # "weekend" / "long weekend"
    if re.search(r'\blong\s+weekend\b', t):
        return 3
    if re.search(r'\bweekend\b', t):
        return 2

    # "<n> week(s)" — digit or word
    m = re.search(r'(\d+|' + '|'.join(_WORD_TO_NUM) + r')\s*week', t)
    if m:
        raw = m.group(1)
        return _WORD_TO_NUM.get(raw, None) or int(raw) * 7

    # "<n> day(s)" or "<n> night(s)" — digit
    m = re.search(r'(\d+)\s*[-\s]?\s*(day|night)', t)
    if m:
        return int(m.group(1))

    # "<word> day(s)" — e.g. "three days", "a day"
    pattern = r'\b(' + '|'.join(_WORD_TO_NUM.keys()) + r')\s+(?:day|night)'
    m = re.search(pattern, t)
    if m:
        return _WORD_TO_NUM[m.group(1)]

    # bare digit adjacent to trip/plan/itinerary keyword
    m = re.search(r'(\d+)\s*(?:day|night|d\b)', t)
    if m:
        return int(m.group(1))

    return None


# ─── System prompt ────────────────────────────────────────────────────────────

def _build_system_prompt(num_days: int) -> str:
    """Build a system prompt that explicitly states the required day count."""
    return f"""You are an expert travel planner. Respond ONLY with a single valid JSON object — no markdown, no prose outside the JSON.

YOU MUST generate exactly {num_days} day(s) in the "days" array. No more, no less.
Keep every field concise so the full JSON fits in one response.

Required structure:
{{
  "message": "<A detailed 6-8 sentence trip narrative — **Journey overview:** Describe the route/journey from origin to destination with travel time and best transport mode (1-2 sentences). **Trip highlights:** Summarise what makes each day special — key experiences, must-see spots, and the overall mood of the trip (2-3 sentences). **Budget snapshot:** Mention the estimated budget range and 1-2 key cost-saving tips (1 sentence). **Food & culture teaser:** Name 2-3 signature dishes or local experiences not to miss (1 sentence). **Insider tip:** Share one secret or off-the-beaten-path highlight for this destination (1 sentence). Use **bold** for place and dish names. Use newlines between sections.>",
  "itinerary": {{
    "destination": "<city>",
    "duration": "{num_days} Days",
    "total_stops": <int>,
    "best_season": "<months>",
    "recommended_stay": "<area + 1 reason>",
    "getting_there": "<best transport + cost + duration>",
    "estimated_budget": {{"budget": "<₹ with brief breakdown>", "mid_range": "<₹>", "luxury": "<₹>"}},
    "travel_tips": ["<tip1>", "<tip2>", "<tip3>"],
    "days": [
      {{
        "day": 1,
        "theme": "<max 4 words>",
        "summary": "<2-3 sentences describing the day arc: what the morning energy feels like, the afternoon highlight, and the evening wind-down experience>",
        "schedule": [
          {{
            "time": "9:00 AM",
            "place": "<name>",
            "address": "<locality, city, state>",
            "category": "<Beach|Temple|Heritage|Museum|Market|Viewpoint|Restaurant|Hotel>",
            "activity": "<2 sentences: what to do here and why it is worth visiting>",
            "duration": "<e.g. 1.5 hours>",
            "entry_fee": "<fee or Free>",
            "tips": "<one short tip>",
            "transport_to_next": "<mode + cost + time>"
          }}
        ],
        "meals": {{"breakfast": "<place + dish>", "lunch": "<place + dish>", "dinner": "<place + dish>"}}
      }}
      ... repeat for ALL {num_days} days ...
    ]
  }},
  "booking": {{
    "destination_search": "<city>",
    "hotel_area": "<area>",
    "nearest_airport": "<name (CODE)>",
    "nearest_railway": "<station name>"
  }},
  "location_query": "<destination city, state>",
  "place_names_for_geocoding": ["<place + city>"]
}}

Rules:
- days array MUST have exactly {num_days} objects (day 1 through day {num_days}).
- Use 3-4 stops per day.
- DO NOT include a "places" array — it is auto-generated from schedule.
- All place_names_for_geocoding entries must include the city name.
"""


# ─── JSON parser ─────────────────────────────────────────────────────────────

def _try_parse_json(raw: str) -> Dict[str, Any]:
    """Attempt JSON parse with progressively more aggressive recovery."""
    raw = raw.strip()

    # Strip markdown fences
    if raw.startswith("```"):
        parts = raw.split("```")
        raw = parts[1] if len(parts) > 1 else raw
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()

    # Trim to first '{' … last '}'
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end != -1 and end > start:
        raw = raw[start:end + 1]

    return json.loads(raw)


# ─── Day-specific follow-up detector ─────────────────────────────────────────

def _extract_specific_day(text: str) -> Optional[int]:
    """
    If the user is asking about a specific day (e.g. 'what to do on day 3',
    'tell me about day 2 activities'), return that day number.
    Returns None if this is a full itinerary request rather than a day follow-up.
    """
    t = text.lower().strip()

    # Patterns like "day 3", "day 3 activities", "on day 4", "for day 2"
    m = re.search(r'\b(?:on\s+|for\s+|about\s+)?day\s+(\d+)\b', t)
    if m:
        return int(m.group(1))

    # Ordinal words — "second day", "third day"
    ordinals = {
        "second": 2, "third": 3, "fourth": 4,
        "fifth": 5, "sixth": 6, "seventh": 7,
    }
    m = re.search(r'\b(' + '|'.join(ordinals) + r')\s+day\b', t)
    if m:
        return ordinals[m.group(1)]

    # "day two", "day three" — word form
    word_num = {
        "one": 1, "two": 2, "three": 3, "four": 4,
        "five": 5, "six": 6, "seven": 7,
    }
    m = re.search(r'\bday\s+(' + '|'.join(word_num) + r')\b', t)
    if m:
        return word_num[m.group(1)]

    return None


def _build_day_detail_prompt(specific_day: int, user_message: str, prev_itinerary_context: str) -> str:
    """Build a focused prompt for a single-day detail follow-up."""
    return (
        f"The user is asking about Day {specific_day} of their itinerary.\n"
        f"User message: {user_message}\n\n"
        f"Previous itinerary context (if any):\n{prev_itinerary_context}\n\n"
        f"[Reminder: output exactly 1 day (day {specific_day}) in the JSON days array. "
        f"Keep the same JSON structure but only include day {specific_day}.]"
    )



# ─── Main agent ──────────────────────────────────────────────────────────────

async def run_itinerary_agent(
    user_message: str,
    conversation_history: List[Dict[str, str]],
) -> Dict[str, Any]:
    """Generate a structured trip itinerary for exactly the number of days requested.
    Also handles day-specific follow-up questions (e.g. 'tell me about day 3')."""

    # 1a. Check if this is a day-specific follow-up (e.g. "what to do on day 2")
    specific_day = _extract_specific_day(user_message)

    # 1b. Detect requested day count (used for full itinerary requests)
    num_days = _extract_num_days(user_message) if not specific_day else None

    # 1c. If specific_day follow-up but no prior itinerary context, fall back to full plan
    #     Try to extract destination and trip length from conversation history
    prev_itinerary_context = ""
    history_destination = ""
    history_num_days = 3  # default
    for turn in reversed(conversation_history[-10:]):
        if turn.get("role") != "assistant":
            continue
        # Prefer structured full_response (more reliable than regex on text)
        fr = turn.get("full_response") or {}
        itin = fr.get("itinerary") if isinstance(fr, dict) else None
        if itin and isinstance(itin, dict):
            if itin.get("destination") and not history_destination:
                history_destination = itin["destination"]
            dur_str = itin.get("duration", "")
            dur_m = re.search(r"(\d+)", str(dur_str))
            if dur_m:
                history_num_days = int(dur_m.group(1))
            if not prev_itinerary_context:
                prev_itinerary_context = f"destination={history_destination}, days={history_num_days}"
            if history_destination:
                break
        # Fallback: regex scan of plain content text
        ctx = turn.get("content", "")[:600]
        dest_m = re.search(r'"destination"\s*:\s*"([^"]+)"', ctx)
        if dest_m and not history_destination:
            history_destination = dest_m.group(1)
        days_m = re.search(r'"duration"\s*:\s*"(\d+)', ctx)
        if days_m:
            history_num_days = int(days_m.group(1))
        if not prev_itinerary_context and ctx:
            prev_itinerary_context = ctx
        if history_destination:
            break

    if specific_day and not history_destination:
        # No prior context to build on — treat as a general itinerary request for that day
        specific_day = None

    if specific_day:
        # ── Day-specific follow-up path ──────────────────────────────────
        # Re-generate just the requested day within the known trip context
        logger.info(f"Day-specific follow-up: day {specific_day} (dest={history_destination})")
        num_days_for_context = max(specific_day, history_num_days)
        system_prompt = _build_system_prompt(num_days_for_context)
        enriched_msg = (
            f"{user_message}\n\n"
            f"Previous trip context — destination: {history_destination}, "
            f"total days: {history_num_days}.\n"
            f"[Reminder: output all {num_days_for_context} days but focus detail on Day {specific_day}. "
            f"You MUST include day {specific_day} in the days array.]"
        )
        max_tok = min(16000, max(6000, num_days_for_context * 1500 + 1500))
        llm = get_llm(temperature=0.6, max_tokens=max_tok)
        messages = [SystemMessage(content=system_prompt)]
        # Include the last assistant message for context
        for turn in conversation_history[-4:]:
            if turn["role"] == "user":
                messages.append(HumanMessage(content=turn["content"]))
        messages.append(HumanMessage(content=enriched_msg))
        num_days = num_days_for_context

    else:
        # ── Full itinerary path ──────────────────────────────────────────
        num_days = num_days or 3
        num_days = max(1, min(num_days, 14))   # clamp 1–14
        logger.info(f"Itinerary request: {num_days} days detected from: {user_message[:80]!r}")

        # 2. Token budget: ~1500 tokens/day + 1500 base overhead; cap at 16000
        max_tok = min(16000, max(6000, num_days * 1500 + 1500))

        llm = get_llm(temperature=0.6, max_tokens=max_tok)

        system_prompt = _build_system_prompt(num_days)
        user_prompt = (
            f"{user_message}\n\n"
            f"[Reminder: output exactly {num_days} days (day 1 to day {num_days}) in the JSON days array.]"
        )

        messages = [SystemMessage(content=system_prompt)]
        for turn in conversation_history[-4:]:
            if turn["role"] == "user":
                messages.append(HumanMessage(content=turn["content"]))
        messages.append(HumanMessage(content=user_prompt))

    # 3. Invoke with one automatic retry if day count is wrong
    for attempt in range(2):
        try:
            response = await llm.ainvoke(messages)
            raw = response.content
            data = _try_parse_json(raw)

            days_returned = len(data.get("itinerary", {}).get("days", []))
            logger.info(f"Attempt {attempt+1}: got {days_returned}/{num_days} days")

            # If truncated and we have a retry left, ask to continue from where it stopped
            if days_returned < num_days and attempt == 0:
                missing_from = days_returned + 1
                logger.warning(f"Only {days_returned} days returned, retrying for days {missing_from}–{num_days}")
                retry_prompt = (
                    f"The previous response only included days 1–{days_returned}. "
                    f"Please provide the COMPLETE itinerary again with all {num_days} days. "
                    f"Keep fields shorter if needed — brevity over completeness. "
                    f"Original request: {user_message}"
                )
                messages_retry = [
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=retry_prompt),
                ]
                response = await llm.ainvoke(messages_retry)
                data = _try_parse_json(response.content)
                days_returned = len(data.get("itinerary", {}).get("days", []))
                logger.info(f"Retry returned {days_returned}/{num_days} days")

            break  # success — exit retry loop

        except json.JSONDecodeError as e:
            if attempt == 1:
                logger.warning(f"JSON parse failed on retry: {e}")
                dest_match = re.search(
                    r"(?:to|in|for|from\s+\w+\s+to)\s+([A-Za-z]+(?:\s+[A-Za-z]+)?)",
                    user_message, re.I,
                )
                dest = dest_match.group(1).strip() if dest_match else ""
                return {
                    "message": (
                        f"I have your {num_days}-day trip plan ready! "
                        "The response was too large to parse fully. "
                        "Try requesting fewer days or a simpler itinerary."
                    ),
                    "places": [],
                    "location_query": dest,
                    "place_names_for_geocoding": [],
                }
            # first attempt failed — retry with same messages
            continue

        except Exception as e:
            logger.error(f"Itinerary agent error: {e}")
            raise

    # 4. Auto-build places list from schedule (always, so the UI has card data)
    places = []
    for day in data.get("itinerary", {}).get("days", []):
        for idx, slot in enumerate(day.get("schedule", [])):
            places.append({
                "name": slot.get("place", ""),
                "category": "Itinerary Stop",
                "description": slot.get("activity", ""),
                "address": slot.get("address", ""),
                "best_time": slot.get("time", ""),
                "entry_fee": slot.get("entry_fee", ""),
                "tips": slot.get("tips", ""),
                "day": day.get("day", 1),
                "slot_index": idx,
            })
    data["places"] = places

    # 5. Enrich place_names_for_geocoding with city if missing
    destination = data.get("itinerary", {}).get("destination", "")
    if destination and data.get("place_names_for_geocoding"):
        data["place_names_for_geocoding"] = [
            pn if destination.lower() in pn.lower() else f"{pn}, {destination}"
            for pn in data["place_names_for_geocoding"]
        ]

    if not data.get("location_query") and destination:
        data["location_query"] = destination

    logger.info(
        f"Itinerary done — destination={destination}, "
        f"days={len(data.get('itinerary', {}).get('days', []))}/{num_days}, "
        f"places={len(data.get('places', []))}"
    )
    return data