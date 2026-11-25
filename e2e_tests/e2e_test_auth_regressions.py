import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from e2e_test_backend import app, db_manager
from backend.auth.deps import get_current_user
from backend.routers.agent import CLAIM_LOCKS
from backend.services.redis_service import session_store
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect


class OrderAuthorization(unittest.TestCase):
    def setUp(self):
        self.customer = {'id': 'e2e_test_customer', 'email': 'e2e_test_customer@example.invalid', 'role': 'customer'}
        self.other = {**self.customer, 'id': 'e2e_test_other', 'email': 'e2e_test_other@example.invalid'}
        self.user = self.customer
        app.dependency_overrides[get_current_user] = lambda: self.user
        self.addCleanup(app.dependency_overrides.clear)
        self.client = TestClient(app)
        self.order_id = 'ORD-E2E-AUTH'
        self.row = {'id': self.order_id, 'order_number': self.order_id, 'customer_id': self.customer['id'],
                    'order_items': [], 'status': 'delivered'}
        database = MagicMock()
        query = database.table.return_value.select.return_value
        query.eq.return_value = query
        query.single.return_value.execute.return_value = SimpleNamespace(data=self.row)
        self.enterContext(patch.object(db_manager, 'client', database))
        self.enterContext(patch.object(db_manager, 'get_policies', return_value={}))
        self.enterContext(patch.object(session_store, '_database_client', return_value=None))
        self.enterContext(patch.object(session_store, 'memory_store', {}))

    def test_order_detail_requires_customer_ownership(self):
        self.assertEqual(self.client.get(f'/api/orders/{self.order_id}').status_code, 200)
        self.user = self.other
        self.assertEqual(self.client.get(f'/api/orders/{self.order_id}').status_code, 404)

    def test_direct_chat_start_requires_customer_ownership(self):
        body = {'order_id': self.order_id, 'reset': True}
        self.assertEqual(self.client.post('/api/chat/start', json=body).status_code, 200)
        self.user = self.other
        self.assertEqual(self.client.post('/api/chat/start', json=body).status_code, 404)

    def test_chat_message_cannot_bind_another_customers_order(self):
        self.user = self.other
        response = self.client.post('/api/chat/start', json={}).json()
        session_id = response['session_id']
        message = self.client.post('/api/chat/message', json={'session_id': session_id, 'message': self.order_id})
        self.assertEqual(message.status_code, 200)
        self.assertEqual(message.json()['current_state'], 'GREETING')
        self.assertIsNone(session_store.get_session(session_id)['order_id'])


class QueueResetAuthorization(unittest.TestCase):
    def test_only_admin_can_clear_claims_and_sessions(self):
        user = {'id': 'e2e_test_staff', 'role': 'agent'}
        app.dependency_overrides[get_current_user] = lambda: user
        self.addCleanup(app.dependency_overrides.clear)
        with patch.object(db_manager, 'clear_all_claims') as clear_claims, \
             patch.object(session_store, 'clear_all_sessions') as clear_sessions, \
             patch.object(db_manager, 'record_audit_log') as audit:
            client = TestClient(app)
            self.assertEqual(client.post('/api/agent/reset-queue').status_code, 403)
            clear_claims.assert_not_called()
            clear_sessions.assert_not_called()
            user['role'] = 'admin'
            self.assertEqual(client.post('/api/agent/reset-queue').status_code, 200)
            clear_claims.assert_called_once()
            clear_sessions.assert_called_once()
            self.assertEqual(audit.call_args.kwargs['actor_id'], user['id'])


class AgentActorBinding(unittest.TestCase):
    def test_case_actions_use_the_authenticated_actor(self):
        user = {'id': 'e2e_test_agent_a', 'full_name': 'Agent A', 'role': 'agent'}
        claim_id = 'e2e_test_agent_claim'
        session_id = 'e2e_test_agent_session'
        app.dependency_overrides[get_current_user] = lambda: user
        self.addCleanup(app.dependency_overrides.clear)
        self.addCleanup(CLAIM_LOCKS.pop, claim_id, None)
        claim = {'id': claim_id, 'status': 'flagged', 'refund_amount': 100}
        session = {'claim_id': claim_id, 'messages': []}
        with patch.object(db_manager, 'get_claim', return_value=claim), patch.object(db_manager, 'update_claim'), \
             patch.object(session_store, 'get_session', return_value=session), patch.object(session_store, 'set_session'):
            client = TestClient(app)
            case = f'/api/agent/claims/{claim_id}'
            actor = {'agent_id': user['id'], 'agent_name': 'Agent A'}
            self.assertEqual(client.post(case + '/lock', json=actor).status_code, 200)
            user.update(id='e2e_test_agent_b', full_name='Agent B')
            for action in ('lock', 'unlock', 'resolve'):
                with self.subTest(action=action):
                    self.assertEqual(client.post(case + '/' + action, json={**actor, 'action': 'approve'}).status_code, 409)
            message = {**actor, 'session_id': session_id, 'message': 'e2e_test_reply'}
            self.assertEqual(client.post('/api/chat/agent-message', json=message).status_code, 409)
            user.update(role='admin')
            reply = client.post('/api/chat/agent-message', json=message)
            self.assertEqual(reply.status_code, 200)
            self.assertEqual(reply.json()['message']['agent_id'], user['id'])
            self.assertEqual(reply.json()['message']['agent_name'], user['full_name'])


class WebSocketAuthorization(unittest.TestCase):
    def setUp(self):
        self.path = '/ws/chat/e2e_test_socket'
        self.owner = {'id': 'e2e_test_socket_owner', 'email': 'owner@example.invalid', 'role': 'customer'}
        self.other = {'id': 'e2e_test_socket_other', 'email': 'other@example.invalid', 'role': 'customer'}
        accounts = {'e2e_test_owner': self.owner, 'e2e_test_other': self.other}

        def get_user(token):
            account = accounts.get(token)
            return SimpleNamespace(user=SimpleNamespace(**account, user_metadata={}) if account else None)

        self.enterContext(patch.object(db_manager, 'client', SimpleNamespace(auth=SimpleNamespace(get_user=get_user))))
        self.enterContext(patch.object(db_manager, 'get_user_profile', side_effect=lambda ident: next(a for a in accounts.values() if a['id'] == ident)))
        self.enterContext(patch.object(session_store, '_database_client', return_value=None))
        self.enterContext(patch.object(session_store, 'memory_store', {}))
        session_store.set_session('e2e_test_socket', {'customer_id': self.owner['id'], 'session_id': 'e2e_test_socket',
                                                     'current_state': 'GREETING', 'messages': []})
        self.client = TestClient(app)

    def test_denies_missing_invalid_and_other_customers_tokens(self):
        for token in (None, 'e2e_test_invalid', 'e2e_test_other'):
            with self.subTest(token=token), self.assertRaises(WebSocketDisconnect):
                headers = {'Authorization': f'Bearer {token}'} if token else {}
                with self.client.websocket_connect(self.path, headers=headers):
                    self.fail('Unauthorized WebSocket handshake was accepted')

    def test_socket_requires_existing_session_and_keeps_owner_message_envelopes(self):
        headers = {'Authorization': 'Bearer e2e_test_owner'}
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect(self.path + '_missing', headers=headers):
                self.fail('An unknown session was accepted')
        with self.client.websocket_connect(self.path, headers=headers) as socket:
            socket.send_json({'message': ' '})
            self.assertEqual(socket.receive_json()['type'], 'error')
            socket.send_json({'message': 'What is the return window?'})
            self.assertEqual(socket.receive_json()['type'], 'typing')
            self.assertEqual(socket.receive_json()['type'], 'message')


if __name__ == '__main__':
    unittest.main()
