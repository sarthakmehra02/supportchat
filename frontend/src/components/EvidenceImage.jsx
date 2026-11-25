import React, { useEffect, useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';

export function useEvidenceUrl(src, { claimId, sessionId }) {
    const { user } = useAuth();
    const protectedSource = typeof src === 'string' && src.startsWith('/api/media/');
    const key = protectedSource && user?.id && (claimId || sessionId)
        ? JSON.stringify([user.id, claimId, sessionId, src])
        : null;
    const [resolved, setResolved] = useState(null);

    useEffect(() => {
        if (!key) return;
        const controller = new AbortController();
        api.getEvidenceLink(src, { claimId, sessionId, signal: controller.signal }).then(
            url => { if (!controller.signal.aborted) setResolved({ key, url }); },
            () => { if (!controller.signal.aborted) setResolved({ key, failed: true }); },
        );
        return () => controller.abort();
    }, [key, src, claimId, sessionId]);

    if (!protectedSource) return { url: src };
    if (!key) return { failed: true };
    return resolved?.key === key ? resolved : {};
}

export function EvidenceImage({ src, claimId, sessionId, ...props }) {
    const { url } = useEvidenceUrl(src, { claimId, sessionId });
    return <img {...props} src={url || undefined} />;
}
