"""
agents/budget_agent.py – LLM-backed trip budget estimator
Generates per-category cost ranges for budget / mid-range / luxury tiers.
"""
import json
import logging
from typing import Any, Dict, List, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from backend.utils.llm import get_llm

logger = logging.getLogger(__name__)

BUDGET_SYSTEM = """You are an expert travel budget consultant for South India.
Respond ONLY with a single valid JSON object — no markdown, no prose outside the JSON.

Required structure:
{
  "destination": "<city, state>",
  "num_days": <int>,
  "summary": "<2-sentence overview of overall cost expectations for this destination>",
  "tiers": {
    "budget": {
      "label": "Budget Traveller",
      "total_per_day": <int in INR>,
      "total_trip": <int>,
      "categories": [
        {"name": "Accommodation", "icon": "🏨", "amount": <int>, "note": "<hostel/guesthouse type>"},
        {"name": "Food", "icon": "🍽️", "amount": <int>, "note": "<street food, local dhabas>"},
        {"name": "Transport", "icon": "🚌", "amount": <int>, "note": "<bus, auto-rickshaw>"},
        {"name": "Entry Fees", "icon": "🎫", "amount": <int>, "note": "<temples, monuments>"},
        {"name": "Shopping", "icon": "🛍️", "amount": <int>, "note": "<souvenirs, textiles>"},
        {"name": "Miscellaneous", "icon": "💡", "amount": <int>, "note": "<tips, water, toiletries>"}
      ]
    },
    "mid_range": {
      "label": "Mid-Range Traveller",
      "total_per_day": <int>,
      "total_trip": <int>,
      "categories": [same 6 categories with higher amounts]
    },
    "luxury": {
      "label": "Luxury Traveller",
      "total_per_day": <int>,
      "total_trip": <int>,
      "categories": [same 6 categories with luxury amounts]
    }
  },
  "money_tips": ["<tip1>", "<tip2>", "<tip3>"],
  "best_value_picks": [
    {"name": "<specific restaurant or market name>", "why": "<why it gives best value>"},
    {"name": "<specific accommodation name>", "why": "<why it gives best value>"}
  ]
}

All amounts in Indian Rupees (INR) per person per day unless noted. Be specific and realistic for the destination — Ooty costs differ from Chennai which differ from Kerala backwaters. total_trip = total_per_day * num_days.
"""


async def run_budget_agent(
    destination: str,
    num_days: int = 3,
    conversation_history: Optional[List[Dict[str, str]]] = None,
) -> Optional[Dict[str, Any]]:
    """
    Generate a detailed budget breakdown for destination × num_days.
    Returns parsed JSON dict or None on failure.
    """
    llm = get_llm(temperature=0.4, max_tokens=2500)
    messages = [SystemMessage(content=BUDGET_SYSTEM)]

    if conversation_history:
        for turn in conversation_history[-4:]:
            if turn["role"] == "user":
                messages.append(HumanMessage(content=turn["content"]))

    prompt = (
        f"Generate a detailed trip budget for {destination} for {num_days} day(s). "
        "Include realistic INR amounts for all 3 tiers."
    )
    messages.append(HumanMessage(content=prompt))

    try:
        response = await llm.ainvoke(messages)
        raw = response.content.strip()

        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        raw = raw.strip()

        if not raw.startswith("{"):
            start = raw.find("{")
            if start != -1:
                raw = raw[start:]
        if not raw.endswith("}"):
            end = raw.rfind("}")
            if end != -1:
                raw = raw[: end + 1]

        data = json.loads(raw)
        data["num_days"] = num_days  # ensure it's set
        return data

    except json.JSONDecodeError as e:
        logger.warning(f"Budget agent JSON parse error: {e}")
        return None
    except Exception as e:
        logger.error(f"Budget agent error: {e}")
        return None
