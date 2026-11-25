import asyncio
import io
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from e2e_test_backend import app, db_manager
from backend.routers.chat import MAX_IMAGE_UPLOAD_BYTES, MAX_VIDEO_FILE_SIZE_BYTES, upload_image, upload_video
from backend.services.evidence_storage import evidence_storage
from backend.services.redis_service import session_store
from backend.services.video_task_runner import video_task_runner
from fastapi.testclient import TestClient
from fastapi import HTTPException, UploadFile


class MediaAuthorization(unittest.TestCase):
    claim_id = 'e2e_test_claim'
    image = '/api/media/images/e2e_test_photo.png'
    original = '/api/media/videos/e2e_test_video.mp4'
    playback = '/api/media/playback/e2e_test_video.mp4'
    signed_url = 'https://e2e_test_storage.invalid/signed-object'

    def setUp(self):
        roles = {'owner': 'customer', 'other': 'customer', 'agent': 'agent', 'admin': 'admin'}
        accounts = {name: {'id': 'e2e_test_' + name, 'role': role} for name, role in roles.items()}
        users = {name: SimpleNamespace(id=acc['id'], email=f'{name}@example.invalid', user_metadata={})
                 for name, acc in accounts.items()}
        provider = SimpleNamespace(auth=SimpleNamespace(get_user=lambda token: SimpleNamespace(user=users.get(token))))
        self.enterContext(patch.object(db_manager, 'client', provider))
        self.enterContext(patch.object(db_manager, 'get_user_profile', side_effect=lambda ident: accounts[ident.removeprefix('e2e_test_')]))
        claim = {'id': self.claim_id, 'customer_id': accounts['owner']['id'], 'image_url': self.image,
                 'video_evidence': {'videos_summary': [{'storage_path': self.original}]}}
        self.enterContext(patch.object(db_manager, 'get_claim', side_effect=lambda ident: claim if ident == self.claim_id else None))
        self.enterContext(patch.object(db_manager, 'get_claim_videos', return_value=[]))
        session = {'customer_id': accounts['owner']['id'], 'image_url': self.image, 'messages': []}
        self.enterContext(patch.object(session_store, 'get_session', side_effect=lambda ident: session if ident == 'e2e_test_session' else None))
        self.sign = self.enterContext(patch.object(evidence_storage, 'signed_url', return_value=self.signed_url))
        self.preview = self.enterContext(patch.object(evidence_storage, 'playback_bytes', return_value=b'e2e_test_preview'))
        self.client = TestClient(app, follow_redirects=False)

    def get(self, path, actor=None, **kwargs):
        headers = {'Authorization': f'Bearer {actor}'} if actor else {}
        return self.client.get(path, headers=headers | kwargs.pop('headers', {}), **kwargs)

    def test_anonymous_and_other_customer_cannot_fetch_claim_evidence(self):
        for path in (self.image, self.original, self.playback):
            with self.subTest(path=path):
                self.assertEqual(self.get(path, params={'claim_id': self.claim_id}).status_code, 401)
                self.assertEqual(self.get(path, 'other', params={'claim_id': self.claim_id}).status_code, 404)
        self.sign.assert_not_called()
        self.preview.assert_not_called()

    def test_owner_and_claim_staff_can_read_only_evidence_attached_to_a_claim(self):
        for actor in ('owner', 'agent', 'admin'):
            with self.subTest(actor=actor):
                response = self.get(self.image, actor, params={'claim_id': self.claim_id})
                self.assertEqual(response.status_code, 307)
                self.assertEqual(response.headers['location'], self.signed_url)
        self.assertEqual(self.get(self.image, 'owner').status_code, 404)
        self.assertEqual(self.get(self.image + '.other', 'owner', params={'claim_id': self.claim_id}).status_code, 404)
        ranged = self.get(self.playback, 'owner', params={'claim_id': self.claim_id}, headers={'Range': 'bytes=0-2'})
        self.assertEqual(ranged.status_code, 206)
        self.assertEqual(ranged.content, b'e2e')

    def test_browser_can_resolve_owned_session_photo_without_exposing_bearer(self):
        path = self.image.replace('/api/media/', '/api/media-link/')
        params = {'session_id': 'e2e_test_session'}
        self.assertEqual(self.get(path, 'other', params=params).status_code, 404)
        response = self.get(path, 'owner', params=params)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'url': self.signed_url})
        self.assertIn('no-store', response.headers['cache-control'])

    def test_upload_cannot_attach_unsupplied_or_foreign_media(self):
        with patch('backend.routers.chat.chat_fsm.handle_image_submission') as submit:
            response = self.client.post('/api/chat/upload-image', headers={'Authorization': 'Bearer owner'},
                                        data={'session_id': 'e2e_test_session', 'image_url': self.image + '.foreign'})
        self.assertEqual(response.status_code, 400)
        submit.assert_not_called()

    def test_partial_photo_storage_failure_rolls_back_only_this_request(self):
        image = b'\x89PNG\r\n\x1a\n' + b'e2e_test_fixture'
        files = [('files', (f'e2e_test_photo_{index}.png', image, 'image/png')) for index in range(3)]
        with patch.object(evidence_storage, 'put', side_effect=[self.image, OSError('synthetic write failure')]) as put, \
             patch.object(evidence_storage, 'remove') as remove:
            response = self.client.post('/api/chat/upload-photos', headers={'Authorization': 'Bearer owner'},
                                        data={'session_id': 'e2e_test_session'}, files=files)
        self.assertEqual(response.status_code, 503)
        remove.assert_called_once_with('images', [call.args[1] for call in put.call_args_list])

    def test_customer_ownership_on_other_claim_and_session_routes(self):
        sid = 'e2e_test_session'
        headers = {'Authorization': 'Bearer other'}
        self.assertEqual(self.get(f'/api/claims/{self.claim_id}', 'other').status_code, 404)
        for route in ('history', 'video-session-status'):
            with self.subTest(route=route):
                self.assertEqual(self.get(f'/api/chat/{route}/{sid}', 'other').status_code, 403)
        with patch.object(video_task_runner, 'get_task_status', return_value={'session_id': sid}):
            self.assertEqual(self.get('/api/chat/video-status/e2e_test_task', 'other').status_code, 403)
        for route in ('message', 'handover'):
            with self.subTest(route=route):
                reply = self.client.post(f'/api/chat/{route}', json={'session_id': sid, 'message': 'e2e_test_message'}, headers=headers)
                self.assertEqual(reply.status_code, 403)
        for route, field in (('upload-image', 'file'), ('upload-photos', 'files'), ('upload-video', 'files')):
            with self.subTest(route=route):
                reply = self.client.post(f'/api/chat/{route}', data={'session_id': sid},
                                         files={field: ('e2e_test_fixture', b'test data')}, headers=headers)
                self.assertEqual(reply.status_code, 403)
        rating = self.client.post('/api/chat/rate-agent', json={'claim_id': self.claim_id, 'agent_id': 'e2e_test_staff', 'rating': 5}, headers=headers)
        self.assertEqual(rating.status_code, 403)

    def test_known_oversized_uploads_are_rejected_before_a_file_read(self):
        class UnreadableFixture(io.BytesIO):
            def read(self, *args):
                raise AssertionError('Oversized upload should not be read')

        user = {'id': 'e2e_test_owner', 'role': 'customer'}
        sid = 'e2e_test_session'
        image = UploadFile(UnreadableFixture(), filename='e2e_test_large.png', size=MAX_IMAGE_UPLOAD_BYTES + 1)
        video = UploadFile(UnreadableFixture(), filename='e2e_test_large.mp4', size=MAX_VIDEO_FILE_SIZE_BYTES + 1)
        with self.assertRaises(HTTPException) as image_error:
            asyncio.run(upload_image(session_id=sid, image_url=None, defect_description='', file=image, user=user))
        with self.assertRaises(HTTPException) as video_error:
            upload_video(session_id=sid, files=[video], sync=True, defect_description='', user=user)
        self.assertEqual((image_error.exception.status_code, video_error.exception.status_code), (413, 413))


if __name__ == '__main__':
    unittest.main()
