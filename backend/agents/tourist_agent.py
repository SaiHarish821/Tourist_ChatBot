"""
agents/tourist_agent.py – handles general tourist recommendations with rich detail
"""
import json
import logging
from typing import Any, Dict, List

from langchain_core.messages import HumanMessage, SystemMessage
from backend.utils.llm import get_llm

logger = logging.getLogger(__name__)

TOURIST_SYSTEM = """You are a highly knowledgeable AI assistant. You can answer ANY question the user asks —
travel planning, general knowledge, recommendations, explanations, how-to questions, theatre/cinema
listings, local services, food, history, science, technology, current events, or anything else.

For TRAVEL-related questions (places to visit, itineraries, hotels, restaurants, routes):
  Respond with rich place cards, quick facts, and a map-ready location_query.

For NON-TRAVEL questions (movies, theatres, services, facts, how-to, recommendations, etc.):
  Respond with a helpful, detailed answer in the "message" field. Leave "places" as an empty array
  and omit or null-out quick_facts, booking, and location_query.

Respond ONLY with a single valid JSON object — no markdown, no prose outside the JSON:
{
  "message": "<Detailed, helpful response to the user's question. For travel: 8-10 sentences covering highlights, food, hidden gems, practical tips with **bold** place/dish names. For general questions: give a thorough, direct, useful answer — include specific names, addresses, prices, tips, or steps as relevant. Use **bold** for key terms. Use newlines between sections.>",
  "places": [
    {
      "name": "<place name>",
      "category": "<Tourist Spot|Beach|Temple|Museum|Restaurant|Hotel|Historical|Nature|Market|Viewpoint|Cinema|Theatre|Service|Other>",
      "description": "<4-5 sentences describing what this place is, what makes it notable, the best experience here, a detail most people miss, and practical visit info>",
      "best_time": "<specific time or N/A>",
      "entry_fee": "<fee, ticket price, or Free>",
      "tips": "<very specific insider tip>",
      "address": "<locality, city, state>",
      "rating": <1-5 float>,
      "duration_suggested": "<e.g. 2-3 hours or N/A>",
      "highlights": ["<highlight1>", "<highlight2>", "<highlight3>"]
    }
  ],
  "quick_facts": {
    "best_season": "<months with reason, or null>",
    "language": "<local language or null>",
    "currency_tip": "<money tip or null>",
    "transport": "<how to get there/around or null>"
  },
  "booking": {
    "destination_search": "<city or search term>",
    "hotel_area": "<best area or null>",
    "nearest_airport": "<name (CODE) or null>",
    "nearest_railway": "<station name or null>"
  },
  "location_query": "<city, state for map centering — or empty string if not location-based>",
  "place_names_for_geocoding": ["<place name + city, state>"]
}

IMPORTANT RULES:
- For non-travel questions with specific locations (e.g. theatres, restaurants, cinemas), populate
  the "places" array with those locations so they appear on the map.
- For fully general questions (e.g. how does X work, write me Y), return empty places array and
  empty location_query — the message alone is the answer.
- Return 4-8 places when relevant. Each place_names_for_geocoding entry MUST include city and state.
- Never refuse a question by saying you are only a travel assistant.
"""


async def run_tourist_agent(
    user_message: str,
    conversation_history: List[Dict[str, str]],
) -> Dict[str, Any]:
    """
    Calls the LLM to generate detailed tourist recommendations.
    Returns parsed JSON dict.
    """
    llm = get_llm(temperature=0.75, max_tokens=5000)

    messages = [SystemMessage(content=TOURIST_SYSTEM)]

    # Inject last 6 turns of context
    for turn in conversation_history[-6:]:
        if turn["role"] == "user":
            messages.append(HumanMessage(content=turn["content"]))
        else:
            messages.append(HumanMessage(content=f"[Assistant previously said]: {turn['content'][:400]}"))

    messages.append(HumanMessage(content=user_message))

    try:
        response = await llm.ainvoke(messages)
        raw = response.content.strip()

        # Strip markdown fences if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        raw = raw.strip()

        # Attempt to extract a JSON object if there is leading/trailing noise
        if not raw.startswith("{"):
            brace_start = raw.find("{")
            if brace_start != -1:
                raw = raw[brace_start:]
        if not raw.endswith("}"):
            brace_end = raw.rfind("}")
            if brace_end != -1:
                raw = raw[:brace_end + 1]

        data = json.loads(raw)
        return data

    except json.JSONDecodeError as e:
        logger.warning(f"Tourist agent JSON parse error: {e} | raw={response.content[:200]}")
        # Never return raw JSON as message — give a clean fallback
        return {
            "message": "Here are some great places to explore in South India! Ask me for more details about any specific destination.",
            "places": [],
            "location_query": "",
            "place_names_for_geocoding": [],
        }
    except Exception as e:
        logger.error(f"Tourist agent error: {e}")
        raise