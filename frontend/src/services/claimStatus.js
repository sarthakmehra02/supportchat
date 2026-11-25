const CLOSED_CLAIM_STATUSES = new Set([
    'approved', 'auto_approved', 'agent_approved',
    'rejected', 'auto_rejected', 'agent_rejected',
    'partially_refunded',
]);

/** @param {unknown} status */
export const isClaimClosed = (status) => CLOSED_CLAIM_STATUSES.has(String(status || '').toLowerCase());
