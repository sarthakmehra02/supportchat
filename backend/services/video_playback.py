"""Create cached browser-compatible previews while preserving original evidence."""
from pathlib import Path
import subprocess
from threading import Lock

import imageio_ffmpeg

_encode_lock = Lock()


def browser_preview(original: Path) -> Path:
    preview = original.with_name(original.stem + '.browser.mp4')
    if preview.exists() and preview.stat().st_mtime >= original.stat().st_mtime:
        return preview
    with _encode_lock:
        if preview.exists() and preview.stat().st_mtime >= original.stat().st_mtime:
            return preview
        temporary = preview.with_suffix('.partial.mp4')
        try:
            subprocess.run([
                imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-loglevel', 'error',
                '-y', '-i', str(original), '-map', '0:v:0', '-map', '0:a:0?',
                '-vf', "scale=w='min(1280,iw)':h=-2", '-c:v', 'libx264',
                '-preset', 'fast', '-crf', '23', '-pix_fmt', 'yuv420p',
                '-threads', '2', '-c:a', 'aac', '-b:a', '128k',
                '-movflags', '+faststart', str(temporary),
            ], check=True, capture_output=True, timeout=90)
            temporary.replace(preview)
        finally:
            temporary.unlink(missing_ok=True)
    return preview
