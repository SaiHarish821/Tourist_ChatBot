# 🗺️ TravelMind AI – Tourist & Location Chatbot

An AI-powered tourist assistant chatbot built with **Azure AI Foundry**, **LangGraph multi-agent system**, **Google Maps API**, **FastAPI**, and **vanilla JavaScript**.

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| 🤖 Multi-Agent AI | 5 specialised LangGraph agents working in concert |
| 🗺️ Live Maps | Google Maps embeds directly inside the chat UI |
| 📍 Place Discovery | Recommendations with geocoded markers |
| 🗓️ Itineraries | Day-by-day trip plans with time-slot scheduling |
| 🔍 Nearby Search | Real-time nearby place discovery via Places API |
| 💬 Context Memory | Conversation history stored in SQLite |
| 🎨 Travel UI | Ocean-themed dark interface with animated elements |

---

## 🏗️ Architecture

```
User Browser
     │
     ▼
FastAPI (main.py)
     │
     ▼
LangGraph Orchestrator (agents/graph.py)
     │
     ├──► Intent Classifier
     │         │
     │    ┌────┴───────────────┐
     │    ▼          ▼         ▼
     │  Tourist    Nearby   Itinerary
     │  Agent      Agent     Agent
     │    │          │         │
     │    └────┬─────┘─────────┘
     │         ▼
     │      Maps Agent  ──► Google Maps APIs
     │         │                (Geocode, Places, Directions)
     │         ▼
     │      Merge Node
     │         │
     ▼         ▼
SQLite    JSON Response
Memory    { message, places, map_preview }
```

### Agents

| Agent | Role |
|-------|------|
| **Tourist Agent** | Natural language recommendations, descriptions, tips |
| **Maps Agent** | Geocoding, coordinate resolution, map_preview builder |
| **Nearby Discovery Agent** | Google Places Nearby Search around an anchor |
| **Itinerary Agent** | Day-by-day trip planning with time slots |
| **Memory Agent** | Conversation history via SQLite |

---

## 🚀 Quick Start

### Prerequisites
- Python 3.10+
- Azure AI Foundry account with an OpenAI deployment (GPT-4o recommended)
- Google Maps Platform account with the following APIs enabled:
  - **Maps Embed API** ✓
  - **Geocoding API** ✓
  - **Places API** ✓

### 1. Clone / extract the project

```bash
cd tourist-chatbot
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env with your keys
```

```env
# Azure AI Foundry
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
AZURE_OPENAI_API_KEY=your_key_here
AZURE_OPENAI_API_VERSION=2024-08-01-preview
AZURE_OPENAI_DEPLOYMENT=gpt-4o

# Google Maps
GOOGLE_MAPS_API_KEY=your_google_maps_key
```

### 3. Start (Linux / macOS)

```bash
chmod +x scripts/start.sh
./scripts/start.sh
```

### 3. Start (Windows)

```cmd
scripts\start.bat
```

### 4. Open browser

```
http://localhost:8000
```

---

## 📁 Project Structure

```
tourist-chatbot/
├── main.py                          # FastAPI app entry-point
├── requirements.txt
├── .env.example
├── .gitignore
│
├── backend/
│   ├── config.py                    # Pydantic settings
│   ├── database.py                  # Async SQLite setup
│   ├── agents/
│   │   ├── graph.py                 # LangGraph orchestrator
│   │   ├── tourist_agent.py         # Tourist recommendations
│   │   ├── maps_agent.py            # Geocoding + map preview
│   │   ├── nearby_agent.py          # Google Places nearby
│   │   ├── itinerary_agent.py       # Trip planning
│   │   └── memory_agent.py          # Chat history
│   ├── models/
│   │   └── schemas.py               # Pydantic request/response
│   └── utils/
│       ├── llm.py                   # Azure OpenAI client
│       └── maps.py                  # Google Maps helpers
│
├── frontend/
│   ├── templates/
│   │   └── index.html               # Main SPA
│   └── static/
│       ├── css/style.css            # TravelMind design system
│       └── js/app.js                # Chat UI logic
│
├── data/                            # SQLite database (auto-created)
└── scripts/
    ├── start.sh
    └── start.bat
```

---

## 🔌 API Reference

### `POST /chat`

**Request:**
```json
{
  "conversation_id": "optional-uuid",
  "message": "Best tourist places in Chennai"
}
```

**Response:**
```json
{
  "conversation_id": "uuid",
  "message": "Chennai is a vibrant coastal city...",
  "intent": "tourist",
  "places": [
    {
      "name": "Marina Beach",
      "category": "Beach",
      "description": "World's second-longest beach...",
      "lat": 13.0499,
      "lng": 80.2824,
      "rating": 4.5,
      "best_time": "Early morning or evening",
      "entry_fee": "Free"
    }
  ],
  "map_preview": {
    "center": { "lat": 13.0499, "lng": 80.2824 },
    "zoom": 13,
    "markers": [
      {
        "name": "Marina Beach",
        "lat": 13.0499,
        "lng": 80.2824,
        "type": "Beach"
      }
    ],
    "route": null,
    "map_type": "roadmap"
  }
}
```

### `GET /conversations`
Returns the 20 most recent conversations.

### `GET /health`
Returns API key configuration status.

---

## 💬 Example Queries

```
Tourist places near Marina Beach
Best sunset spots in Tamil Nadu
One-day itinerary for Pondicherry
Restaurants near Kapaleeshwarar Temple
Hotels near Ooty botanical garden
Beaches near Mahabalipuram
Weekend trip from Chennai
Historical places in Thanjavur
```

---

## ⚙️ Google Maps Setup

1. Go to [console.cloud.google.com](https://console.cloud.google.com)
2. Create a project → Enable APIs:
   - Maps Embed API
   - Maps JavaScript API  
   - Geocoding API
   - Places API
   - Directions API (optional, for routes)
3. Create an API key under **Credentials**
4. Restrict the key to your domain / `localhost` for security

> **Without a Maps API key:** The chatbot still works — recommendations and itineraries are generated, but the map panel shows a "Open in Google Maps" link instead of an embedded map.

---

## 🧪 Development

```bash
# Run with auto-reload
uvicorn main:app --reload --port 8000

# View API docs
open http://localhost:8000/docs
```

---

## 🔧 Customisation

- **Add a new destination** – Modify the `TOURIST_SYSTEM` prompt in `backend/agents/tourist_agent.py`
- **Change map zoom / radius** – Edit `run_nearby_agent()` in `nearby_agent.py`
- **Add route directions** – Set `route` in the `MapPreview` response using the Directions API
- **Extend UI** – Edit `frontend/static/css/style.css` and `frontend/static/js/app.js`

---

## 📄 License

MIT – free to use and modify.
