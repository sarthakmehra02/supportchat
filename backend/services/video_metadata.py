"""Read metadata from original video evidence without re-encoding it."""
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import re
import subprocess

import imageio_ffmpeg


@lru_cache(maxsize=128)
def _read_metadata(path: str, modified: int, size: int) -> dict:
    try:
        # A probe exits with 1 because no output is requested; stderr contains
        # the ORIGINAL container and stream metadata, including creation_time.
        result = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-i', path],
                                capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=15)
        tags = {}
        in_metadata = False
        for line in result.stderr.splitlines():
            if line.strip() == 'Metadata:':
                in_metadata = True
                continue
            if in_metadata:
                match = re.match(r'^\s{4,}([^:]+?)\s*:\s*(.*)$', line)
                if match:
                    tags.setdefault(match[1].strip(), match[2].strip())
                else:
                    in_metadata = False
        lower = {key.lower(): val for key, val in tags.items()}
        def first(*keys):
            return next((lower[k] for k in keys if lower.get(k)), None)
        location = {key: val for key, val in tags.items() if 'location' in key.lower() or 'gps' in key.lower()}
        return {
            'Source': 'Original video container', 'Status': 'Extracted' if tags else 'Not recorded',
            'Make': first('com.apple.quicktime.make', 'make', 'manufacturer'),
            'Model': first('com.apple.quicktime.model', 'com.oplus.product.model', 'com.android.model', 'model'),
            'DateTime': first('com.apple.quicktime.creationdate', 'creation_time', 'date'),
            'HasGPS': bool(location), 'GPSInfo': location, 'RawTags': tags,
        }
    except (OSError, subprocess.SubprocessError):
        return {'Source': 'Original video container', 'Status': 'Unavailable', 'RawTags': {}}


def extract_video_metadata(original: Path) -> dict:
    try:
        stat = original.stat()
    except OSError:
        return {'Source': 'Original video container', 'Status': 'Original unavailable', 'RawTags': {}}
    return deepcopy(_read_metadata(str(original), stat.st_mtime_ns, stat.st_size))


def summarize_video_metadata(videos: list) -> dict:
    sources = [{'video_id': v.get('video_id') or v.get('id'),
                'filename': v.get('filename') or v.get('original_filename'),
                **v['metadata']} for v in videos if v.get('metadata')]
    if not sources:
        return {}
    result = dict(sources[0])
    result['Videos'] = sources
    result['HasGPS'] = any(v.get('HasGPS', False) for v in sources)
    return result


def enrich_existing_video_metadata(claim: dict) -> None:
    """Expose retained original metadata for older claims at read time."""
    from backend.services.evidence_storage import cloud_video_metadata
    videos = claim.get('videos') or (claim.get('video_evidence') or {}).get('videos_summary') or []
    for video in videos:
        if video.get('metadata'):
            continue
        storage = video.get('storage_path') or ''
        if storage.startswith('/api/media/videos/'):
            filename = storage.removeprefix('/api/media/videos/')
            if filename == Path(filename).name:
                try:
                    video['metadata'] = cloud_video_metadata(filename)
                except Exception:
                    video['metadata'] = {'Source': 'Original video container', 'Status': 'Unavailable'}
    if videos:
        summary = summarize_video_metadata(videos)
        if summary:
            claim['exif_data'] = {**(claim.get('exif_data') or {}), **summary}
