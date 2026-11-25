from fastapi import HTTPException

from backend.auth.deps import can_view_claim
from backend.db.supabase_client import db_manager
from backend.services.evidence_storage import evidence_storage
from backend.services.redis_service import session_store


def _references(record):
    for key in ('image_url', 'storage_path', 'storage_url', 'preview_url', 'video_url', 'frame_url'):
        value = record.get(key)
        if isinstance(value, str):
            yield value
    yield from record.get('image_urls') or ()


def require_media_access(kind, filename, user, claim_id=None, session_id=None):
    """Grant access only to an object attached to an authorized claim or owned session."""
    original_kind = 'videos' if kind == 'playback' else kind
    try:
        storage_key = evidence_storage.key(original_kind, filename)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail='Evidence not found') from exc
    paths = (f'/api/media/{original_kind}/{filename}', storage_key)

    if session_id and not claim_id:
        state = session_store.get_session(session_id)
        if state and user.get('id') and str(state.get('customer_id')) == str(user['id']):
            if any(reference in paths for reference in _references(state)):
                return
            claim_id = state.get('claim_id')

    claim = db_manager.get_claim(claim_id) if claim_id else None
    if claim and can_view_claim(claim, user):
        if any(reference in paths for reference in _references(claim)):
            return
        evidence = claim.get('video_evidence') or {}
        if original_kind in ('videos', 'frames'):
            summaries = evidence.get('videos_summary' if original_kind == 'videos' else 'frames_summary') or ()
            if any(reference in paths for item in summaries for reference in _references(item)):
                return
            for video in db_manager.get_claim_videos(claim['id']):
                records = (video,) if original_kind == 'videos' else db_manager.get_claim_video_frames(video.get('id') or video.get('video_id'))
                if any(reference in paths for record in records for reference in _references(record)):
                    return
        elif original_kind == 'images':
            if any(reference in paths for reference in db_manager.get_claim_image_paths(claim['id'])):
                return
    raise HTTPException(status_code=404, detail='Evidence not found')
