// Poll sequentially: no overlapping requests and exactly one completion.
export async function waitForVideoTask(fetchStatus, { onProgress, signal, intervalMs = 1500, timeoutMs = 900000 } = {}) {
    const started = Date.now();
    while (Date.now() - started < timeoutMs) {
        if (signal?.aborted) throw new DOMException('Cancelled', 'AbortError');
        const status = await fetchStatus(signal);
        if (signal?.aborted) throw new DOMException('Cancelled', 'AbortError');
        onProgress?.(status);
        if (status.status === 'COMPLETED') return status.result || {};
        if (status.status === 'FAILED') throw new Error(status.error || 'Video verification failed');
        await new Promise((resolve, reject) => {
            const cancel = () => { clearTimeout(timer); reject(new DOMException('Cancelled', 'AbortError')); };
            const timer = setTimeout(() => { signal?.removeEventListener('abort', cancel); resolve(); }, intervalMs);
            signal?.addEventListener('abort', cancel, { once: true });
        });
    }
    throw new Error('Verification is taking longer than expected. Reopen this claim to check its status.');
}
