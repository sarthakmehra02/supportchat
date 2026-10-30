import sys
import os
import json
import datetime

# Ensure project root is in sys.path when running from inside backend/
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from typing import Dict, List

from backend.config import settings
from backend.routers import chat, claims, agent, auth, admin, products, orders
from backend.services.llm_service import llm_service
from backend.services.fraud_detection import fraud_pipeline
from backend.services.policy_service import policy_engine
from backend.db.supabase_client import db_manager
from backend.services.redis_service import session_store


app = FastAPI(
    title=settings.APP_NAME,
    description="AI-Powered Customer Refund Claims & Fraud Detection System",
    version="1.0.0"
)

# CORS Middleware Configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Rate Limiting Middleware (In-Memory Sliding Window) ────────────────────────
import time
from fastapi import Request
from starlette.responses import JSONResponse

_IP_REQUEST_LOG: Dict[str, List[float]] = {}
RATE_LIMIT_WINDOW_SECONDS = 60
MAX_REQUESTS_PER_WINDOW = 120

@app.middleware("http")
async def rate_limiting_middleware(request: Request, call_next):
    # Exempt non-API and static routes
    if not request.url.path.startswith("/api"):
        return await call_next(request)

    client_ip = request.client.host if request.client else "127.0.0.1"
    now = time.time()

    # Clean old requests
    window_start = now - RATE_LIMIT_WINDOW_SECONDS
    history = _IP_REQUEST_LOG.get(client_ip, [])
    history = [ts for ts in history if ts > window_start]

    if len(history) >= MAX_REQUESTS_PER_WINDOW:
        return JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded. Maximum 120 requests per minute allowed."},
            headers={"Retry-After": "60"}
        )

    history.append(now)
    _IP_REQUEST_LOG[client_ip] = history

    response = await call_next(request)
    return response

@app.on_event("startup")
async def startup_event():
    settings.validate_secrets(strict=False)

# Register API Routers
app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(products.router)
app.include_router(orders.router)
app.include_router(chat.router)
app.include_router(claims.router)
app.include_router(agent.router)

# ── Static Evidence Media and Product Seed Directories ─────────────────────────
from fastapi.staticfiles import StaticFiles

uploads_evidence_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "uploads", "evidence"))
os.makedirs(os.path.join(uploads_evidence_dir, "videos"), exist_ok=True)
os.makedirs(os.path.join(uploads_evidence_dir, "frames"), exist_ok=True)

seed_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "seed"))
if os.path.exists(seed_dir):
    app.mount("/seed", StaticFiles(directory=seed_dir), name="seed")

app.mount("/api/media", StaticFiles(directory=uploads_evidence_dir), name="media")

@app.get("/")
def root():
    return {
        "status": "online",
        "app": settings.APP_NAME,
        "version": "1.0.0",
        "nvidia_nim_configured": bool(settings.NVIDIA_NIM_API_KEY),
        "supabase_configured": db_manager.is_connected
    }

# Active WebSocket Connection Manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, List[WebSocket]] = {}

    async def connect(self, session_id: str, websocket: WebSocket):
        await websocket.accept()
        if session_id not in self.active_connections:
            self.active_connections[session_id] = []
        self.active_connections[session_id].append(websocket)

    def disconnect(self, session_id: str, websocket: WebSocket):
        if session_id in self.active_connections:
            if websocket in self.active_connections[session_id]:
                self.active_connections[session_id].remove(websocket)

    async def send_message(self, session_id: str, message_data: dict):
        if session_id in self.active_connections:
            for connection in self.active_connections[session_id]:
                await connection.send_text(json.dumps(message_data))

ws_manager = ConnectionManager()

@app.websocket("/ws/chat/{session_id}")
async def websocket_chat_endpoint(websocket: WebSocket, session_id: str):
    await ws_manager.connect(session_id, websocket)
    try:
        while True:
            raw_data = await websocket.receive_text()
            data = json.loads(raw_data)
            
            user_text = (data.get("message") or "").strip()
            state = session_store.get_session(session_id) or {
                "session_id": session_id,
                "customer_id": f"cust_{session_id[:8]}",
                "current_state": "GREETING",
                "messages": []
            }

            # Echo receipt & trigger response
            await ws_manager.send_message(session_id, {
                "type": "typing",
                "status": "AI is analyzing..."
            })

            # Process state turn
            current_state = state.get("current_state", "GREETING")

            state["messages"].append({
                "sender": "customer",
                "text": user_text,
                "timestamp": datetime.datetime.utcnow().isoformat()
            })

            if current_state == "GREETING":
                state["order_id"] = user_text
                state["current_state"] = "COLLECT_PRODUCT"
            elif current_state == "COLLECT_PRODUCT":
                state["product_name"] = user_text
                state["current_state"] = "COLLECT_DEFECT"
            elif current_state == "COLLECT_DEFECT":
                state["defect_description"] = user_text
                state["current_state"] = "REQUEST_PHOTO"

            bot_reply = llm_service.generate_response(state["current_state"], state["messages"], user_text)
            
            state["messages"].append({
                "sender": "bot",
                "text": bot_reply,
                "timestamp": datetime.datetime.utcnow().isoformat()
            })

            session_store.set_session(session_id, state)

            await ws_manager.send_message(session_id, {
                "type": "message",
                "bot_message": bot_reply,
                "current_state": state["current_state"],
                "session_id": session_id
            })

    except WebSocketDisconnect:
        ws_manager.disconnect(session_id, websocket)
    except Exception as e:
        ws_manager.disconnect(session_id, websocket)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG)

