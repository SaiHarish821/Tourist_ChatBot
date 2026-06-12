"""
main.py – FastAPI application entry-point
"""
import logging
import os
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import get_settings
from backend.database import init_db, get_db
from backend.models.schemas import ChatRequest, ChatResponse, ConversationSummary, TravelSuggestion
from backend.agents.graph import run_graph
from backend.agents.memory_agent import (
    get_or_create_conversation,
    save_message,
    get_conversation_history,
    get_conversation_messages,
    list_conversations,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
)
logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs("data", exist_ok=True)
    await init_db()
    logger.info("Database initialised ✓")
    yield


app = FastAPI(
    title="AI Tourist & Location Chatbot",
    description="LangGraph multi-agent tourist assistant powered by Azure AI Foundry",
    version="2.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─── API routes ────────────────────────────────────────────────────────────────

@app.post("/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    db: AsyncSession = Depends(get_db),
):
    """Main chat endpoint – routes through LangGraph multi-agent system."""
    logger.info(f"Chat request: '{request.message[:80]}' | conv={request.conversation_id}")

    conv_id = await get_or_create_conversation(
        db, request.conversation_id, request.message
    )
    history = await get_conversation_history(db, conv_id)
    await save_message(db, conv_id, "user", request.message)

    try:
        result = await run_graph(request.message, history)
    except ValueError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        logger.error(f"Graph error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Agent processing failed")

    # Save the full result so conversation replay works perfectly
    await save_message(
        db,
        conv_id,
        "assistant",
        result["message"],
        map_data=result.get("map_preview"),
        places_data=result.get("places"),
        full_response=result,          # ← entire agent result persisted
    )

    return ChatResponse(
        conversation_id=conv_id,
        message=result["message"],
        places=result.get("places", []),
        map_preview=result.get("map_preview"),
        intent=result.get("intent"),
        itinerary=result.get("itinerary"),
        booking=result.get("booking"),
        quick_facts=result.get("quick_facts"),
        travel_suggestions=[
            TravelSuggestion(**s) for s in result.get("travel_suggestions", [])
        ],
        weather=result.get("weather"),
        budget=result.get("budget"),
        comparison=result.get("comparison"),
    )


@app.get("/conversations", response_model=List[ConversationSummary])
async def get_conversations(db: AsyncSession = Depends(get_db)):
    return await list_conversations(db)


@app.get("/conversations/{conversation_id}/messages")
async def get_messages(
    conversation_id: str,
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    """Return all messages for a conversation including full rich response data."""
    messages = await get_conversation_messages(db, conversation_id)
    if not messages:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return messages


@app.get("/conversations/{conversation_id}/export")
async def export_itinerary(
    conversation_id: str,
    fmt: str = "text",
    db: AsyncSession = Depends(get_db),
):
    """Export the itinerary from a conversation as plain text or HTML."""
    from fastapi.responses import PlainTextResponse, HTMLResponse
    messages = await get_conversation_messages(db, conversation_id)
    if not messages:
        raise HTTPException(status_code=404, detail="Conversation not found")

    itin = None
    for m in reversed(messages):
        if m.get("role") == "assistant" and m.get("full_response"):
            fr = m["full_response"]
            if fr.get("itinerary"):
                itin = fr["itinerary"]
                break

    if not itin:
        raise HTTPException(status_code=404, detail="No itinerary found in this conversation")

    dest_slug = itin.get("destination", "trip").replace(" ", "-")

    if fmt == "html":
        lines = []
        lines.append(f"<h1>&#128507; {itin.get('destination','Trip')} Itinerary</h1>")
        lines.append(f"<p><b>Duration:</b> {itin.get('duration','')} &nbsp; <b>Best season:</b> {itin.get('best_season','')} &nbsp; <b>Getting there:</b> {itin.get('getting_there','')}</p>")
        if itin.get("estimated_budget"):
            eb = itin["estimated_budget"]
            lines.append(f"<p><b>Budget:</b> {eb.get('budget','')} | Mid-range: {eb.get('mid_range','')} | Luxury: {eb.get('luxury','')}</p>")
        for day in itin.get("days", []):
            lines.append(f"<h2>Day {day['day']} – {day.get('theme','')}</h2>")
            lines.append(f"<p>{day.get('summary','')}</p><ul>")
            for slot in day.get("schedule", []):
                lines.append(f"<li><b>{slot.get('time','')}</b> – <b>{slot.get('place','')}</b> ({slot.get('category','')}) — {slot.get('activity','')}</li>")
            lines.append("</ul>")
        html_content = f"<html><head><meta charset='UTF-8'><title>Itinerary</title><style>body{{font-family:sans-serif;max-width:800px;margin:40px auto;padding:0 20px;line-height:1.6}}h1{{color:#E8715A}}h2{{color:#F0A500;border-bottom:1px solid #eee;padding-bottom:4px}}</style></head><body>{''.join(lines)}</body></html>"
        return HTMLResponse(
            content=html_content,
            headers={"Content-Disposition": f'attachment; filename="itinerary-{dest_slug}.html"'},
        )
    else:
        lines = []
        lines.append(f"{'='*60}")
        lines.append(f"  {itin.get('destination','TRIP').upper()} – TRAVEL ITINERARY")
        lines.append(f"{'='*60}")
        lines.append(f"Duration     : {itin.get('duration','')}")
        lines.append(f"Best Season  : {itin.get('best_season','')}")
        lines.append(f"Getting There: {itin.get('getting_there','')}")
        if itin.get("estimated_budget"):
            eb = itin["estimated_budget"]
            lines.append(f"Budget: {eb.get('budget','')} | Mid-range: {eb.get('mid_range','')} | Luxury: {eb.get('luxury','')}")
        lines.append("")
        for day in itin.get("days", []):
            lines.append(f"{'─'*50}")
            lines.append(f"DAY {day['day']} – {day.get('theme','').upper()}")
            lines.append(f"{'─'*50}")
            lines.append(day.get("summary", ""))
            lines.append("")
            for slot in day.get("schedule", []):
                lines.append(f"  {slot.get('time',''):8} {slot.get('place','')} [{slot.get('category','')}]")
                lines.append(f"           {slot.get('activity','')}")
                if slot.get("entry_fee"):
                    lines.append(f"           Fee: {slot['entry_fee']}")
                lines.append("")
            if day.get("meals"):
                ms = day["meals"]
                if ms.get("breakfast"): lines.append(f"  Breakfast: {ms['breakfast']}")
                if ms.get("lunch"):     lines.append(f"  Lunch:     {ms['lunch']}")
                if ms.get("dinner"):    lines.append(f"  Dinner:    {ms['dinner']}")
                lines.append("")
        if itin.get("travel_tips"):
            lines.append("TRAVEL TIPS:")
            for tip in itin["travel_tips"]:
                lines.append(f"  • {tip}")
        lines.append(f"\nGenerated by TravelMind AI – {itin.get('destination','')}")
        return PlainTextResponse(
            content="\n".join(lines),
            headers={"Content-Disposition": f'attachment; filename="itinerary-{dest_slug}.txt"'},
        )


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "azure_configured": bool(settings.azure_openai_api_key),
        "maps_configured": bool(settings.google_maps_api_key),
    }


# ─── Static files (after API routes) ──────────────────────────────────────────

app.mount(
    "/static",
    StaticFiles(directory="frontend/static"),
    name="static",
)


@app.get("/", include_in_schema=False)
async def serve_index():
    """Serve index.html with Maps API key injected."""
    from fastapi.responses import HTMLResponse
    with open("frontend/templates/index.html", "r", encoding="utf-8") as f:
        html = f.read()
    html = html.replace(
        '"{{ GOOGLE_MAPS_API_KEY }}"',
        f'"{settings.google_maps_api_key}"'
    )
    return HTMLResponse(content=html)


@app.get("/{path:path}", include_in_schema=False)
async def serve_spa(path: str):
    from fastapi.responses import HTMLResponse
    with open("frontend/templates/index.html", "r", encoding="utf-8") as f:
        html = f.read()
    html = html.replace(
        '"{{ GOOGLE_MAPS_API_KEY }}"',
        f'"{settings.google_maps_api_key}"'
    )
    return HTMLResponse(content=html)