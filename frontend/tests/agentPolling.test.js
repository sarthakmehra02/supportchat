import test from 'node:test';
import assert from 'node:assert/strict';
import { chooseQueueClaim, startPolling } from '../src/services/agentPolling.js';

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

test('empty queue clears a stale selection and deleted URL target', () => {
    assert.equal(chooseQueueClaim([], 'deleted', 'deleted'), null);
    const remaining = { id: 'valid', order_id: 'order-1' };
    assert.equal(chooseQueueClaim([remaining], 'deleted', 'deleted'), remaining);
    assert.equal(chooseQueueClaim([remaining], 'valid', null), remaining);
});

test('a removed claim stops polling after its first 404', async () => {
    let calls = 0;
    const stop = startPolling(async () => {
        calls++;
        throw Object.assign(new Error('missing'), { status: 404 });
    }, { immediate: true, intervalMs: 1, onError: err => err.status !== 404 });
    await sleep(25);
    stop();
    assert.equal(calls, 1);
});

test('slow context requests never overlap and unmount prevents another poll', async () => {
    let calls = 0;
    let finish;
    const pending = new Promise(resolve => { finish = resolve; });
    const stop = startPolling(async () => { calls++; await pending; }, { immediate: true, intervalMs: 1 });
    await sleep(15);
    assert.equal(calls, 1);
    stop();
    finish();
    await sleep(15);
    assert.equal(calls, 1);
});

test('backend connection failures back off instead of polling every tick', async () => {
    let calls = 0;
    const stop = startPolling(async () => { calls++; throw new Error('offline'); },
        { immediate: true, intervalMs: 30, maxDelayMs: 120 });
    await sleep(40);
    stop();
    assert.equal(calls, 1);
});
