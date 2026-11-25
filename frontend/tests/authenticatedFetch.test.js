import test from 'node:test';
import assert from 'node:assert/strict';
import { createAuthenticatedFetch } from '../src/services/authenticatedFetch.js';

const session = (token) => ({ data: { session: token ? { access_token: token } : null }, error: null });

test('missing session redirects without sending unauthenticated polling requests', async () => {
    let expired = 0;
    const request = createAuthenticatedFetch({
        auth: { getSession: async () => session(null) },
        fetchImpl: () => assert.fail('must not request without credentials'),
        onExpired: () => expired++,
    });
    await assert.rejects(request('/orders'), { status: 401 });
    assert.equal(expired, 1);
});

test('401 refreshes token once and preserves request body on retry', async () => {
    const calls = [];
    const request = createAuthenticatedFetch({
        auth: { getSession: async () => session('old'), refreshSession: async () => session('new') },
        fetchImpl: async (url, options) => {
            calls.push({ url, ...options });
            return { status: options.headers.Authorization === 'Bearer new' ? 200 : 401 };
        },
    });
    assert.equal((await request('/claims', { method: 'POST', body: '{"test":true}' })).status, 200);
    assert.equal(calls.length, 2);
    assert.equal(calls[1].headers.Authorization, 'Bearer new');
    assert.equal(calls[1].method, 'POST');
    assert.equal(calls[1].body, calls[0].body);
});

test('concurrent orders and claims requests share one refresh', async () => {
    let refreshCount = 0;
    let finish;
    const pending = new Promise(resolve => { finish = resolve; });
    const request = createAuthenticatedFetch({
        auth: { getSession: async () => session('old'), refreshSession: () => { refreshCount++; return pending; } },
        fetchImpl: async (_, options) => ({ status: options.headers.Authorization === 'Bearer new' ? 200 : 401 }),
    });
    const orders = request('/orders');
    const claims = request('/claims');
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(refreshCount, 1);
    finish(session('new'));
    assert.deepEqual((await Promise.all([orders, claims])).map(r => r.status), [200, 200]);
});

test('retry stops after a second 401 and expires the session', async () => {
    let calls = 0;
    let expired = 0;
    const request = createAuthenticatedFetch({
        auth: { getSession: async () => session('old'), refreshSession: async () => session('new') },
        fetchImpl: async () => { calls++; return { status: 401 }; },
        onExpired: () => expired++,
    });
    await assert.rejects(request('/orders'), { status: 401 });
    assert.equal(calls, 2);
    assert.equal(expired, 1);
});

test('failed refresh requires login without retrying the API', async () => {
    let calls = 0;
    const request = createAuthenticatedFetch({
        auth: { getSession: async () => session('old'), refreshSession: async () => ({ error: new Error('invalid refresh token') }) },
        fetchImpl: async () => { calls++; return { status: 401 }; },
    });
    await assert.rejects(request('/orders'), { status: 401 });
    assert.equal(calls, 1);
});

test('forbidden and unavailable responses do not refresh or log the user out', async () => {
    for (const status of [403, 503]) {
        const request = createAuthenticatedFetch({
            auth: { getSession: async () => session('valid'), refreshSession: () => assert.fail('must not refresh') },
            fetchImpl: async () => ({ status }),
            onExpired: () => assert.fail('must not expire'),
        });
        assert.equal((await request('/orders')).status, status);
    }
});

test('an already refreshed token is reused without another refresh', async () => {
    let reads = 0;
    const tokens = [];
    const request = createAuthenticatedFetch({
        auth: { getSession: async () => session(reads++ ? 'new' : 'old'), refreshSession: () => assert.fail('already refreshed') },
        fetchImpl: async (_, options) => { tokens.push(options.headers.Authorization); return { status: tokens.length === 1 ? 401 : 200 }; },
    });
    assert.equal((await request('/orders')).status, 200);
    assert.deepEqual(tokens, ['Bearer old', 'Bearer new']);
});

test('session recovery network outages do not sign the user out', async () => {
    const error = Object.assign(new Error('auth temporarily unavailable'), { status: 503 });
    for (const failDuringRefresh of [false, true]) {
        const request = createAuthenticatedFetch({
            auth: {
                getSession: async () => failDuringRefresh ? session('old') : { error },
                refreshSession: async () => ({ error }),
            },
            fetchImpl: async () => ({ status: 401 }),
            onExpired: () => assert.fail('must preserve session during outages'),
        });
        await assert.rejects(request('/orders'), { status: 503 });
    }
});
