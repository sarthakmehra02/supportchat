import sys
import os
import json
from contextlib import asynccontextmanager

# Ensure project root is in sys.path when running from inside backend/
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi import Depends, FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.security.utils import get_authorization_scheme_param
from pydantic import ValidationError
from typing import Dict, List

from backend.auth.deps import get_current_user
from backend.config import settings
from backend.models.session import SendMessageRequest
from backend.routers import chat, claims, agent, auth, admin, products, orders
from backend.services.fraud_detection import fraud_pipeline
from backend.services.policy_service import policy_engine
from backend.db.supabase_client import db_manager
from backend.services.redis_service import session_store


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.validate_secrets(strict=False)
    yield


app = FastAPI(
    title=settings.APP_NAME,
    description="AI-Powered Customer Refund Claims & Fraud Detection System",
    version="1.0.0",
    lifespan=lifespan,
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


@app.middleware('http')
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
    response.headers.setdefault('Content-Security-Policy', "frame-ancestors 'none'; base-uri 'self'; object-src 'none'")
    return response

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
from backend.services.media_access import require_media_access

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
def video_playback(filename: str, request: Request, claim_id: str | None = None, session_id: str | None = None,
                   user: dict = Depends(get_current_user)):
    if filename != Path(filename).name or Path(filename).suffix.lower() not in {'.mp4', '.mov', '.webm'}:
        raise HTTPException(status_code=404, detail='Video evidence not found')
    require_media_access('playback', filename, user, claim_id, session_id)
    try:
        data = evidence_storage.playback_bytes(filename)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail='Video evidence not found')
    except Exception:
        raise HTTPException(status_code=503, detail='Video preview could not be prepared. Download the original evidence instead.')

    headers = {'Accept-Ranges': 'bytes', 'Cache-Control': 'private, no-store'}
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
def evidence_media(kind: str, filename: str, claim_id: str | None = None, session_id: str | None = None,
                   user: dict = Depends(get_current_user)):
    if kind not in {'videos', 'frames', 'images'}:
        raise HTTPException(status_code=404, detail='Evidence not found')
    require_media_access(kind, filename, user, claim_id, session_id)
    try:
        return RedirectResponse(evidence_storage.signed_url(kind, filename), status_code=307,
                                headers={'Cache-Control': 'private, no-store'})
    except ValueError:
        raise HTTPException(status_code=404, detail='Evidence not found')
    except Exception:
        raise HTTPException(status_code=503, detail='Cloud evidence storage is unavailable')


@app.get('/api/media-link/{kind}/{filename}')
def evidence_link(kind: str, filename: str, claim_id: str | None = None, session_id: str | None = None,
                  user: dict = Depends(get_current_user)):
    if kind not in {'videos', 'frames', 'images', 'playback'}:
        raise HTTPException(status_code=404, detail='Evidence not found')
    require_media_access(kind, filename, user, claim_id, session_id)
    try:
        url = evidence_storage.playback_url(filename) if kind == 'playback' else evidence_storage.signed_url(kind, filename)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail='Evidence not found') from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail='Cloud evidence storage is unavailable') from exc
    return JSONResponse({'url': url}, headers={'Cache-Control': 'private, no-store'})

@app.get("/")
def root():
    return {
        "status": "online",
        "app": settings.APP_NAME,
        "version": "1.0.0",
        "nvidia_nim_configured": bool(settings.NVIDIA_NIM_API_KEY),
        "supabase_configured": db_manager.is_connected
    }


@app.get('/ready')
def readiness():
    """Report database readiness separately from process liveness."""
    try:
        if not db_manager.client:
            raise RuntimeError('Supabase is not configured')
        db_manager.client.table('policies').select('key').limit(1).execute()
    except Exception:
        return JSONResponse({'status': 'degraded', 'database': 'supabase_unavailable'}, status_code=503)
    return {'status': 'ready', 'database': 'supabase'}

# Active WebSocket Connection Manager
class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[tuple[str, str], List[WebSocket]] = {}

    async def connect(self, channel: tuple[str, str], websocket: WebSocket):
        await websocket.accept()
        self.active_connections.setdefault(channel, []).append(websocket)

    def disconnect(self, channel: tuple[str, str], websocket: WebSocket):
        connections = self.active_connections.get(channel, [])
        if websocket in connections:
            connections.remove(websocket)
        if not connections:
            self.active_connections.pop(channel, None)

    async def send_message(self, channel: tuple[str, str], message_data: dict):
        for connection in tuple(self.active_connections.get(channel, [])):
            try:
                await connection.send_json(message_data)
            except (WebSocketDisconnect, RuntimeError):
                self.disconnect(channel, connection)


ws_manager = ConnectionManager()


@app.websocket("/ws/chat/{session_id}")
async def websocket_chat_endpoint(websocket: WebSocket, session_id: str):
    scheme, token = get_authorization_scheme_param(websocket.headers.get('authorization'))
    if scheme.lower() != 'bearer' or not token:
        await websocket.close(code=1008)
        return
    try:
        user = await get_current_user(HTTPAuthorizationCredentials(scheme=scheme, credentials=token))
    except HTTPException:
        await websocket.close(code=1008)
        return
    user_id = str(user.get('id') or '')

    def owns_session():
        state = session_store.get_session(session_id)
        return bool(user_id and state and str(state.get('customer_id')) == user_id)

    if not await run_in_threadpool(owns_session):
        await websocket.close(code=1008)
        return

    channel = (session_id, user_id)
    await ws_manager.connect(channel, websocket)
    try:
        while True:
            raw_data = await websocket.receive_text()
            if len(raw_data) > 65536:
                await websocket.close(code=1009)
                return
            try:
                data = json.loads(raw_data)
            except ValueError:
                data = None
            if not isinstance(data, dict) or not isinstance(data.get('message'), str):
                await websocket.close(code=1008)
                return
            if not await run_in_threadpool(owns_session):
                await websocket.close(code=1008)
                return
            try:
                payload = SendMessageRequest(session_id=session_id, message=data['message'])
            except ValidationError:
                await websocket.send_json({'type': 'error', 'detail': 'Message must contain 1 to 2000 characters.'})
                continue
            await ws_manager.send_message(channel, {'type': 'typing', 'status': 'AI is analyzing...'})
            try:
                result = await run_in_threadpool(chat.send_message, payload, user)
            except HTTPException as error:
                await websocket.send_json({'type': 'error', 'detail': error.detail})
                continue
            await ws_manager.send_message(channel, {
                'type': 'message', 'bot_message': result.bot_message,
                'current_state': result.current_state, 'session_id': session_id,
            })
    except WebSocketDisconnect:
        pass
    finally:
        ws_manager.disconnect(channel, websocket)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG)

