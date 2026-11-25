import { supabase } from './supabase';
import { createAuthenticatedFetch } from './authenticatedFetch';

const API_BASE = '/api';

const authenticatedFetch = createAuthenticatedFetch({
    auth: supabase.auth,
    getDevToken: () => {
        if (import.meta.env.VITE_ALLOW_DEV_AUTH !== 'true') return null;
        try {
            const profile = JSON.parse(localStorage.getItem('dev_auth_profile'));
            return profile ? `dev_token_${profile.role || 'customer'}_${profile.id || 'dev'}` : null;
        } catch (_) { return null; }
    },
    onExpired: () => window.dispatchEvent(new Event('claims:auth-expired')),
});

export const api = {
    async getEvidenceLink(path, { claimId, sessionId, signal }) {
        const query = new URLSearchParams(claimId ? { claim_id: claimId } : { session_id: sessionId });
        const endpoint = path.replace(/^\/api\/media\//, '/api/media-link/');
        const res = await authenticatedFetch(`${endpoint}?${query}`, { signal });
        if (!res.ok) throw new Error('Evidence unavailable');
        return (await res.json()).url;
    },

    // ── Chat Endpoints ─────────────────────────────────────────────────────────
    async startChat(customerId, customerEmail, orderId = null, productName = null, orderAmount = null, reset = false) {
        const payload = {
            customer_id: customerId,
            customer_email: customerEmail,
            order_id: orderId,
            product_name: productName,
            order_amount: orderAmount,
            reset: Boolean(reset)
        };
        const res = await authenticatedFetch(`${API_BASE}/chat/start`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (!res.ok) throw new Error('Failed to start chat session');
        return res.json();
    },

    async sendMessage(sessionId, message) {
        const res = await authenticatedFetch(`${API_BASE}/chat/message`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ session_id: sessionId, message })
        });
        if (!res.ok) throw new Error('Failed to send message');
        return res.json();
    },

    async uploadVideos(sessionId, files, sync = false, defectDescription = '') {
        const formData = new FormData();
        formData.append('session_id', sessionId);
        if (defectDescription.trim()) {
            formData.append('defect_description', defectDescription.trim());
        }
        if (sync) {
            formData.append('sync', 'true');
        }
        for (const file of files) {
            formData.append('files', file);
        }

        const res = await authenticatedFetch(`${API_BASE}/chat/upload-video`, {
            method: 'POST',
            body: formData
        });
        if (!res.ok) {
            let errorText = 'Failed to upload video evidence';
            try {
                const errData = await res.json();
                errorText = errData.detail || errorText;
            } catch (_) {}
            throw new Error(errorText);
        }
        return res.json();
    },

    async getVideoStatus(taskId, signal) {
        const res = await authenticatedFetch(`${API_BASE}/chat/video-status/${encodeURIComponent(taskId)}`, { signal });
        if (!res.ok) throw new Error('Failed to retrieve video verification status');
        return res.json();
    },

    async getSessionVideoStatus(sessionId) {
        const res = await authenticatedFetch(`${API_BASE}/chat/video-session-status/${encodeURIComponent(sessionId)}`);
        if (!res.ok) throw new Error('Failed to retrieve session video status');
        return res.json();
    },

    async uploadImage(sessionId, file, defectDescription = '') {
        const formData = new FormData();
        formData.append('session_id', sessionId);
        if (defectDescription.trim()) {
            formData.append('defect_description', defectDescription.trim());
        }
        if (file) {
            formData.append('file', file);
        }

        const res = await authenticatedFetch(`${API_BASE}/chat/upload-image`, {
            method: 'POST',
            body: formData
        });
        if (!res.ok) throw new Error('Failed to upload defect photo');
        return res.json();
    },

    async uploadPhotos(sessionId, files, defectDescription = '') {
        const formData = new FormData();
        formData.append('session_id', sessionId);
        for (const file of files) formData.append('files', file);
        if (defectDescription.trim()) formData.append('defect_description', defectDescription.trim());
        const res = await authenticatedFetch(`${API_BASE}/chat/upload-photos`, { method: 'POST', body: formData });
        if (!res.ok) {
            let message = 'Failed to verify captured photos';
            try { message = (await res.json()).detail || message; } catch (_) {}
            throw new Error(message);
        }
        return res.json();
    },

    async getChatHistory(sessionId) {
        const res = await authenticatedFetch(`${API_BASE}/chat/history/${encodeURIComponent(sessionId)}`);
        if (!res.ok) {
            const error = new Error(res.status === 404 ? 'This chat session has expired. Please start a new inquiry.' : 'Failed to retrieve chat history');
            error.status = res.status;
            throw error;
        }
        return res.json();
    },

    async escalateToHuman(sessionId, reason = 'Customer requested live specialist') {
        const res = await authenticatedFetch(`${API_BASE}/chat/handover`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ session_id: sessionId, reason })
        });
        if (!res.ok) throw new Error('Failed to escalate to human agent');
        return res.json();
    },

    async sendAgentMessage(sessionId, agentId, agentName, message) {
        const res = await authenticatedFetch(`${API_BASE}/chat/agent-message`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                session_id: sessionId,
                agent_id: agentId,
                agent_name: agentName,
                message
            })
        });
        if (!res.ok) throw new Error('Failed to send agent message');
        return res.json();
    },

    // ── Orders & Customer Endpoints ───────────────────────────────────────────
    async getCustomerOrders() {
        const res = await authenticatedFetch(`${API_BASE}/orders`, {});
        if (!res.ok) throw new Error('Failed to fetch orders');
        return res.json();
    },

    async getOrderDetail(orderId) {
        const res = await authenticatedFetch(`${API_BASE}/orders/${encodeURIComponent(orderId)}`, {});
        if (!res.ok) throw new Error('Failed to fetch order details');
        return res.json();
    },

    // ── Claims & Agent Endpoints ───────────────────────────────────────────────
    async getClaims(status = 'flagged') {
        const res = await authenticatedFetch(`${API_BASE}/agent/claims?status=${encodeURIComponent(status)}`, {});
        if (!res.ok) {
            const error = new Error('Claims service is unavailable. Retrying shortly.');
            error.status = res.status;
            throw error;
        }
        return res.json();
    },

    async getCustomerClaims() {
        const res = await authenticatedFetch(`${API_BASE}/claims`, {});
        if (!res.ok) throw new Error('Failed to fetch your claims');
        return res.json();
    },

    async getCustomerClaim(claimId) {
        const res = await authenticatedFetch(`${API_BASE}/claims/${encodeURIComponent(claimId)}`, {});
        if (!res.ok) throw new Error('Failed to fetch your claim');
        return { claim: await res.json() };
    },

    async getClaimContext(claimId) {
        const res = await authenticatedFetch(`${API_BASE}/agent/claims/${claimId}/context`, {});
        if (!res.ok) {
            const error = new Error(res.status === 404 ? 'This claim no longer exists.' : 'Unable to load claim context. Retrying shortly.');
            error.status = res.status;
            throw error;
        }
        return res.json();
    },

    async resolveClaim(claimId, action, agentId = 'ag_101', agentNotes = '') {
        const res = await authenticatedFetch(`${API_BASE}/agent/claims/${claimId}/resolve`, {
            method: 'POST',
            body: JSON.stringify({ action, agent_id: agentId, agent_notes: agentNotes })
        });
        if (!res.ok) throw new Error('Failed to resolve claim');
        return res.json();
    },

    async lockClaim(claimId, agentId = 'ag_101', agentName = 'Specialist') {
        const res = await authenticatedFetch(`${API_BASE}/agent/claims/${claimId}/lock`, {
            method: 'POST',
            body: JSON.stringify({ agent_id: agentId, agent_name: agentName })
        });
        if (res.status === 409) {
            const err = await res.json();
            const error = new Error(err.detail || 'Case is locked by another specialist.');
            error.status = 409;
            throw error;
        }
        if (!res.ok) throw new Error('Failed to acquire claim lock');
        return res.json();
    },

    async unlockClaim(claimId, agentId = 'ag_101') {
        const res = await authenticatedFetch(`${API_BASE}/agent/claims/${claimId}/unlock`, {
            method: 'POST',
            body: JSON.stringify({ agent_id: agentId })
        });
        if (!res.ok) throw new Error('Failed to release claim lock');
        return res.json();
    },


    async resetClaimsQueue() {
        const res = await authenticatedFetch(`${API_BASE}/agent/reset-queue`, {
            method: 'POST',
        });
        if (!res.ok) {
            const error = await res.json().catch(() => ({}));
            throw new Error(error.detail || 'Failed to clear claim history.');
        }
        return res.json();
    },


    // ── Auth Endpoint ──────────────────────────────────────────────────────────
    async loginAgent(email, password) {
        const res = await fetch(`${API_BASE}/auth/login`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email, password })
        });
        if (!res.ok) throw new Error('Invalid agent login credentials');
        return res.json();
    },

    // ── Admin Endpoints ────────────────────────────────────────────────────────
    async adminGetAnalytics() {
        const res = await authenticatedFetch(`${API_BASE}/admin/analytics`, {});
        if (!res.ok) throw new Error('Failed to fetch analytics');
        return res.json();
    },

    async adminGetAgents() {
        const res = await authenticatedFetch(`${API_BASE}/admin/agents`, {});
        if (!res.ok) throw new Error('Failed to fetch agents');
        return res.json();
    },

    async adminInviteAgent(email, full_name = '', role = 'agent', redirect_to = `${window.location.origin}/accept-invite`) {
        const res = await authenticatedFetch(`${API_BASE}/admin/agents/invite`, {
            method: 'POST',
            body: JSON.stringify({ email, full_name, role, redirect_to })
        });
        if (!res.ok) throw new Error('Failed to invite/convert staff member');
        return res.json();
    },

    async adminDeleteAgent(agentId) {
        const res = await authenticatedFetch(`${API_BASE}/admin/agents/${encodeURIComponent(agentId)}`, {
            method: 'DELETE',
        });
        if (!res.ok) throw new Error('Failed to delete staff member');
        return res.json();
    },

    async adminToggleAgent(agentId, is_active) {
        const res = await authenticatedFetch(`${API_BASE}/admin/agents/${agentId}/status`, {
            method: 'PATCH',
            body: JSON.stringify({ is_active })
        });
        if (!res.ok) throw new Error('Failed to update agent status');
        return res.json();
    },

    async adminUpdateAgentRole(agentId, role) {
        const res = await authenticatedFetch(`${API_BASE}/admin/agents/${encodeURIComponent(agentId)}/role`, {
            method: 'PATCH',
            body: JSON.stringify({ role })
        });
        if (!res.ok) {
            const err = await res.json().catch(() => ({ detail: 'Failed to update staff role' }));
            throw new Error(err.detail || 'Failed to update staff role');
        }
        return res.json();
    },

    async adminGetPolicies() {
        const res = await authenticatedFetch(`${API_BASE}/admin/policies`, {});
        if (!res.ok) throw new Error('Failed to fetch policies');
        return res.json();
    },

    async adminUpdatePolicy(key, value, description = '') {
        const res = await authenticatedFetch(`${API_BASE}/admin/policies/${encodeURIComponent(key)}`, {
            method: 'PUT',
            body: JSON.stringify({ key, value, description })
        });
        if (!res.ok) throw new Error('Failed to update policy');
        return res.json();
    },

    async adminGetProducts() {
        const res = await authenticatedFetch(`${API_BASE}/admin/products`, {});
        if (!res.ok) throw new Error('Failed to fetch products');
        return res.json();
    },

    async adminCreateProduct(product) {
        const res = await authenticatedFetch(`${API_BASE}/admin/products`, {
            method: 'POST',
            body: JSON.stringify(product)
        });
        if (!res.ok) throw new Error('Failed to create product');
        return res.json();
    },

    async adminGetAuditLogs(limit = 100) {
        const res = await authenticatedFetch(`${API_BASE}/admin/audit-logs?limit=${limit}`, {});
        if (!res.ok) throw new Error('Failed to fetch audit logs');
        return res.json();
    },

    async adminGetAILogs(limit = 100) {
        const res = await authenticatedFetch(`${API_BASE}/admin/ai-call-logs?limit=${limit}`, {});
        if (!res.ok) throw new Error('Failed to fetch AI call logs');
        return res.json();
    },

    async rateAgent(claimId, agentId, customerId, rating, comment = '') {
        const res = await authenticatedFetch(`${API_BASE}/chat/rate-agent`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                claim_id: claimId,
                agent_id: agentId,
                customer_id: customerId,
                rating,
                comment
            })
        });
        if (!res.ok) throw new Error('Failed to submit rating');
        return res.json();
    },

    async adminGetAgentRatings() {
        const res = await authenticatedFetch(`${API_BASE}/admin/agent-ratings`, {});
        if (!res.ok) throw new Error('Failed to fetch agent ratings');
        return res.json();
    },
};

