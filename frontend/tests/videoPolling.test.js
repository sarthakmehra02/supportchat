import test from 'node:test';
import assert from 'node:assert/strict';
import { waitForVideoTask } from '../src/services/videoPolling.js';

test('slow requests never overlap and completion is returned once', async () => {
    let active = 0, peak = 0, calls = 0, completions = 0;
    const result = await waitForVideoTask(async () => {
        active++; peak = Math.max(peak, active); calls++;
        await new Promise(resolve => setTimeout(resolve, 5));
        active--;
        return calls === 3 ? { status: 'COMPLETED', result: { messages: [{ sender: 'bot', text: 'Transferred' }] } } : { status: 'ANALYZING' };
    }, { intervalMs: 1, onProgress: status => { if (status.status === 'COMPLETED') completions++; } });
    assert.equal(peak, 1);
    assert.equal(calls, 3);
    assert.equal(completions, 1);
    assert.equal(result.messages.length, 1);
});

test('failure stops polling rather than repeatedly appending errors', async () => {
    let calls = 0;
    await assert.rejects(waitForVideoTask(async () => { calls++; return { status: 'FAILED', error: 'Rejected' }; }), /Rejected/);
    assert.equal(calls, 1);
});

test('closing a view cancels polling without applying a late completion', async () => {
    const controller = new AbortController();
    let updates = 0;
    await assert.rejects(waitForVideoTask(async () => {
        controller.abort();
        return { status: 'COMPLETED', result: {} };
    }, { signal: controller.signal, onProgress: () => updates++ }), { name: 'AbortError' });
    assert.equal(updates, 0);
});
