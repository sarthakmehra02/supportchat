/** @param {Array<{id: string, order_id?: string}>} claims @param {string|null|undefined} currentId @param {string|null|undefined} targetId */
export function chooseQueueClaim(claims, currentId, targetId) {
    return (targetId && claims.find(c => c.id === targetId || c.order_id === targetId))
        || claims.find(c => c.id === currentId) || claims[0] || null;
}

// Schedule after completion so slow requests never overlap. Outages back off.
/** @param {() => Promise<unknown>} task @param {{intervalMs?: number, maxDelayMs?: number, immediate?: boolean, onError?: (error: unknown) => boolean|void}} [options] */
export function startPolling(task, { intervalMs = 2500, maxDelayMs = 60000, immediate = false, onError = () => {} } = {}) {
    let stopped = false;
    /** @type {ReturnType<typeof setTimeout>} */
    let timer;
    let delay = intervalMs;
    const run = async () => {
        try {
            await task();
            delay = intervalMs;
        } catch (error) {
            if (stopped) return;
            if (onError(error) === false) { stopped = true; return; }
            delay = Math.min(delay * 2, maxDelayMs);
        }
        if (!stopped) timer = setTimeout(run, delay);
    };
    timer = setTimeout(run, immediate ? 0 : delay);
    return () => { stopped = true; clearTimeout(timer); };
}
