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
                '-y', '-threads', '1', '-filter_threads', '1',
                '-i', str(original), '-map', '0:v:0', '-map', '0:a:0?',
                # Limit both portrait and landscape preview dimensions. The
                # original is retained separately, so a smaller playback copy
                # preserves evidence while avoiding a full-resolution x264
                # encode that can exceed a 512 MiB container on phone footage.
                '-vf', 'scale=960:960:force_original_aspect_ratio=decrease:force_divisible_by=2',
                '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '25',
                '-pix_fmt', 'yuv420p', '-threads:v', '1',
                '-x264-params', 'ref=1:bframes=0:rc-lookahead=0:sync-lookahead=0',
                '-c:a', 'aac', '-b:a', '96k',
                '-movflags', '+faststart', str(temporary),
            ], check=True, capture_output=True, timeout=90)
            temporary.replace(preview)
        finally:
            temporary.unlink(missing_ok=True)
    return preview
