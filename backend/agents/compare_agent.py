"""
agents/compare_agent.py – side-by-side destination comparison
Generates a structured comparison across 10+ dimensions for 2 destinations.
"""
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from langchain_core.messages import HumanMessage, SystemMessage
from backend.utils.llm import get_llm

logger = logging.getLogger(__name__)

COMPARE_SYSTEM = """You are a South India travel expert. The user wants to compare two destinations.
Respond ONLY with a single valid JSON object — no markdown, no prose outside the JSON.

Required structure:
{
  "dest_a": "<full name, e.g. Ooty, Tamil Nadu>",
  "dest_b": "<full name, e.g. Kodaikanal, Tamil Nadu>",
  "verdict": "<2-sentence overall recommendation — who each destination suits best>",
  "dimensions": [
    {
      "name": "Best For",
      "icon": "🎯",
      "a": "<1-sentence what dest A is best for>",
      "b": "<1-sentence what dest B is best for>",
      "winner": "A" | "B" | "tie"
    },
    {
      "name": "Scenery",
      "icon": "🏞️",
      "a": "<desc>",
      "b": "<desc>",
      "winner": "A" | "B" | "tie"
    },
    {
      "name": "Budget",
      "icon": "💰",
      "a": "<avg daily cost in INR>",
      "b": "<avg daily cost in INR>",
      "winner": "A" | "B" | "tie"
    },
    {
      "name": "Food Scene",
      "icon": "🍽️",
      "a": "<desc>",
      "b": "<desc>",
      "winner": "A" | "B" | "tie"
    },
    {
      "name": "Best Season",
      "icon": "📅",
      "a": "<months>",
      "b": "<months>",
      "winner": "A" | "B" | "tie"
    },
    {
      "name": "Crowd Level",
      "icon": "👥",
      "a": "<Low|Medium|High + brief note>",
      "b": "<Low|Medium|High + brief note>",
      "winner": "A" | "B" | "tie"
    },
    {
      "name": "Accessibility",
      "icon": "🚆",
      "a": "<how to reach>",
      "b": "<how to reach>",
      "winner": "A" | "B" | "tie"
    },
    {
      "name": "Family Friendly",
      "icon": "👨‍👩‍👧",
      "a": "<rating + note>",
      "b": "<rating + note>",
      "winner": "A" | "B" | "tie"
    },
    {
      "name": "Romantic Vibe",
      "icon": "💑",
      "a": "<desc>",
      "b": "<desc>",
      "winner": "A" | "B" | "tie"
    },
    {
      "name": "Unique Experience",
      "icon": "✨",
      "a": "<one unmissable thing only A has>",
      "b": "<one unmissable thing only B has>",
      "winner": "tie"
    }
  ],
  "score_a": <int 0-100 overall travel appeal>,
  "score_b": <int 0-100 overall travel appeal>,
  "quick_picks": {
    "budget_traveller": "<A or B + one-line reason>",
    "luxury_traveller": "<A or B + one-line reason>",
    "nature_lover": "<A or B + one-line reason>",
    "history_buff": "<A or B + one-line reason>",
    "foodie": "<A or B + one-line reason>"
  }
}
"""


def _extract_destinations(message: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Try to pull two destination names from the user message.
    Supports patterns like:
      "compare Chennai and Madurai"
      "Chennai vs Madurai"
      "Chennai or Madurai"
      "difference between Chennai and Pondicherry"
    """
    msg = message.strip()

    # Pattern: "X vs Y", "X versus Y"
    m = re.search(r"(.+?)\s+(?:vs\.?|versus)\s+(.+)", msg, re.I)
    if m:
        return m.group(1).strip(), m.group(2).strip()

    # Pattern: "compare X and Y" / "X and Y"
    m = re.search(
        r"(?:compare|between|comparing)?\s*(.+?)\s+(?:and|or)\s+(.+)",
        msg, re.I
    )
    if m:
        a = m.group(1).strip()
        b = m.group(2).strip()
        # Strip leading junk words from A
        for junk in ("compare", "between", "difference between", "comparing"):
            a = re.sub(rf"^{junk}\s+", "", a, flags=re.I).strip()
        return a, b

    return None, None


async def run_compare_agent(
    user_message: str,
    dest_a: Optional[str] = None,
    dest_b: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Compare two destinations. Destinations may be passed in directly or
    extracted from the user_message.
    Returns parsed comparison dict or None on failure.
    """
    if not dest_a or not dest_b:
        dest_a, dest_b = _extract_destinations(user_message)

    if not dest_a or not dest_b:
        logger.warning(f"compare_agent: could not extract two destinations from: {user_message!r}")
        return None

    llm = get_llm(temperature=0.5, max_tokens=3000)
    messages = [SystemMessage(content=COMPARE_SYSTEM)]
    messages.append(HumanMessage(
        content=f"Compare these two South India destinations in detail: {dest_a} vs {dest_b}"
    ))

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
        return data

    except json.JSONDecodeError as e:
        logger.warning(f"Compare agent JSON parse error: {e}")
        return None
    except Exception as e:
        logger.error(f"Compare agent error: {e}")
        return None
