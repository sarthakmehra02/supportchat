"""Private cloud evidence storage; local disk is used only for temporary processing."""
from pathlib import Path
import tempfile
from functools import lru_cache
from threading import Lock

from backend.services.video_playback import browser_preview
from backend.services.video_metadata import extract_video_metadata

BUCKET = 'claim-evidence'
_playback_lock = Lock()


class EvidenceStorage:
    def bucket(self):
        from backend.db.supabase_client import db_manager
        if not db_manager.client:
            raise RuntimeError('Cloud evidence storage unavailable. No local copy was saved.')
        return db_manager.client.storage.from_(BUCKET)

    @staticmethod
    def key(kind, filename):
        if kind not in {'videos', 'frames', 'images', 'playback'} or filename != Path(filename).name or '/' in filename or '\\' in filename:
            raise ValueError('Invalid evidence path')
        return f'evidence/{kind}/{filename}'

    def put(self, kind, filename, data, mime):
        self.bucket().upload(self.key(kind, filename), data, {'content-type': mime, 'upsert': 'true'})
        return f'/api/media/{kind}/{filename}'

    def download(self, kind, filename):
        return self.bucket().download(self.key(kind, filename))

    def remove(self, kind, filenames):
        if filenames:
            self.bucket().remove([self.key(kind, name) for name in filenames])

    def signed_url(self, kind, filename):
        result = self.bucket().create_signed_url(self.key(kind, filename), 900)
        return result.get('signedURL') or result['signedUrl']

    def exists(self, kind, filename):
        prefix = self.key(kind, filename).rsplit('/', 1)[0]
        return any(row.get('name') == filename for row in self.bucket().list(prefix, {'search': filename}))

    def prepare_video(self, original, filename, mime):
        original = Path(original)
        metadata = extract_video_metadata(original)
        preview = browser_preview(original)
        url = self.put('videos', filename, original.read_bytes(), mime)
        self.put('playback', Path(filename).stem + '.mp4', preview.read_bytes(), 'video/mp4')
        return url, metadata

    def ensure_playback(self, filename):
        preview_name = Path(filename).stem + '.mp4'
        # Migrated originals may not have a preview yet. Generate one in a
        # temporary directory, upload it, and remove temporary files on exit.
        with _playback_lock:
            if not self.exists('playback', preview_name):
                if not self.exists('videos', filename):
                    raise FileNotFoundError(filename)
                data = self.download('videos', filename)
                with tempfile.TemporaryDirectory(prefix='evidence-preview-') as directory:
                    original = Path(directory) / Path(filename).name
                    original.write_bytes(data)
                    self.put('playback', preview_name, browser_preview(original).read_bytes(), 'video/mp4')
        return preview_name

    def playback_url(self, filename):
        preview_name = self.ensure_playback(filename)
        return self.signed_url('playback', preview_name)

    def playback_bytes(self, filename):
        """Return a browser-compatible preview through the app's media route."""
        preview_name = self.ensure_playback(filename)
        return self.download('playback', preview_name)


evidence_storage = EvidenceStorage()


@lru_cache(maxsize=128)
def cloud_video_metadata(filename):
    data = evidence_storage.download('videos', filename)
    with tempfile.TemporaryDirectory(prefix='evidence-metadata-') as directory:
        original = Path(directory) / Path(filename).name
        original.write_bytes(data)
        return extract_video_metadata(original)
