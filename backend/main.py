import sys
import os
import json
import datetime

# Ensure project root is in sys.path when running from inside backend/
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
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
MAX_READ_REQUESTS_PER_WINDOW = 600

@app.middleware("http")
async def rate_limiting_middleware(request: Request, call_next):
    # Exempt non-API and static routes
    if not request.url.path.startswith("/api") or request.url.path.startswith("/api/media/"):
        return await call_next(request)

    client_ip = request.client.host if request.client else "127.0.0.1"
    # UI polling must not consume the separate budget for uploads/messages.
    is_read = request.method in {"GET", "HEAD"}
    limit = MAX_READ_REQUESTS_PER_WINDOW if is_read else MAX_REQUESTS_PER_WINDOW
    rate_key = (client_ip, "read" if is_read else "write")
    now = time.time()

    # Clean old requests
    window_start = now - RATE_LIMIT_WINDOW_SECONDS
    history = _IP_REQUEST_LOG.get(rate_key, [])
    history = [ts for ts in history if ts > window_start]

    if len(history) >= limit:
        return JSONResponse(
            status_code=429,
            content={"detail": f"Rate limit exceeded. Maximum {limit} requests per minute allowed."},
            headers={"Retry-After": "60"}
        )

    history.append(now)
    _IP_REQUEST_LOG[rate_key] = history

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
from fastapi import HTTPException
from fastapi.responses import RedirectResponse, Response
from pathlib import Path
from backend.services.evidence_storage import evidence_storage

seed_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "seed"))

@app.get('/seed/product_images/DEFAULT/front_1.jpg', include_in_schema=False)
def legacy_missing_evidence_image():
    # Older claims stored this nonexistent filename instead of a null image URL.
    # Keep them readable without presenting a catalog photo as customer evidence.
    return Response(
        '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="240" viewBox="0 0 640 240">'
        '<rect width="640" height="240" fill="#F7F5F0"/>'
        '<text x="320" y="124" text-anchor="middle" font-family="sans-serif" font-size="18" fill="#5B6563">'
        'No evidence image uploaded</text></svg>',
        media_type='image/svg+xml',
    )

if os.path.exists(seed_dir):
    app.mount("/seed", StaticFiles(directory=seed_dir), name="seed")

@app.get('/api/media/playback/{filename}')
def video_playback(filename: str, request: Request):
    if filename != Path(filename).name or Path(filename).suffix.lower() not in {'.mp4', '.mov'}:
        raise HTTPException(status_code=404, detail='Video evidence not found')
    try:
        data = evidence_storage.playback_bytes(filename)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail='Video evidence not found')
    except Exception:
        raise HTTPException(status_code=503, detail='Video preview could not be prepared. Download the original evidence instead.')

    headers = {'Accept-Ranges': 'bytes', 'Cache-Control': 'private, max-age=300'}
    range_header = request.headers.get('range')
    if range_header:
        try:
            unit, byte_range = range_header.split('=', 1)
            if unit != 'bytes' or ',' in byte_range:
                raise ValueError('Unsupported byte range')
            start_text, end_text = byte_range.split('-', 1)
            size = len(data)
            start = int(start_text) if start_text else max(0, size - int(end_text))
            end = int(end_text) if end_text and start_text else size - 1
            if start < 0 or end < start or start >= size:
                raise ValueError('Range is not satisfiable')
            end = min(end, size - 1)
            headers.update({
                'Content-Range': f'bytes {start}-{end}/{size}',
                'Content-Length': str(end - start + 1),
            })
            return Response(content=data[start:end + 1], status_code=206, media_type='video/mp4', headers=headers)
        except (ValueError, TypeError):
            return Response(status_code=416, headers={'Content-Range': f'bytes */{len(data)}'})

    headers['Content-Length'] = str(len(data))
    return Response(content=data, media_type='video/mp4', headers=headers)

@app.get('/api/media/{kind}/{filename}')
def evidence_media(kind: str, filename: str):
    if kind not in {'videos', 'frames', 'images'}:
        raise HTTPException(status_code=404, detail='Evidence not found')
    try:
        return RedirectResponse(evidence_storage.signed_url(kind, filename), status_code=307)
    except ValueError:
        raise HTTPException(status_code=404, detail='Evidence not found')
    except Exception:
        raise HTTPException(status_code=503, detail='Cloud evidence storage is unavailable')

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

