import { supabase } from './supabase';

const API_BASE = '/api';

async function getAuthHeaders(extraHeaders = {}) {
    const headers = { 'Content-Type': 'application/json', ...extraHeaders };
    try {
        const { data: { session } } = await supabase.auth.getSession();
        if (session?.access_token) {
            headers['Authorization'] = `Bearer ${session.access_token}`;
            return headers;
        }
    } catch (_) {}

    const dev = localStorage.getItem('dev_auth_profile');
    if (dev) {
        try {
            const p = JSON.parse(dev);
            headers['Authorization'] = `Bearer dev_token_${p.role || 'customer'}_${p.id || 'dev'}`;
            return headers;
        } catch (_) {}
    }

    // Default fallback token for dev mode
    headers['Authorization'] = 'Bearer dev_token_admin_system';
    return headers;
}

export const api = {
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
        const res = await fetch(`${API_BASE}/chat/start`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (!res.ok) throw new Error('Failed to start chat session');
        return res.json();
    },

    async sendMessage(sessionId, message) {
        const res = await fetch(`${API_BASE}/chat/message`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ session_id: sessionId, message })
        });
        if (!res.ok) throw new Error('Failed to send message');
        return res.json();
    },

    async uploadVideos(sessionId, files, sync = false) {
        const formData = new FormData();
        formData.append('session_id', sessionId);
        if (sync) {
            formData.append('sync', 'true');
        }
        for (const file of files) {
            formData.append('files', file);
        }

        const res = await fetch(`${API_BASE}/chat/upload-video`, {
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

    async getVideoStatus(taskId) {
        const res = await fetch(`${API_BASE}/chat/video-status/${encodeURIComponent(taskId)}`);
        if (!res.ok) throw new Error('Failed to retrieve video verification status');
        return res.json();
    },

    async getSessionVideoStatus(sessionId) {
        const res = await fetch(`${API_BASE}/chat/video-session-status/${encodeURIComponent(sessionId)}`);
        if (!res.ok) throw new Error('Failed to retrieve session video status');
        return res.json();
    },

    async uploadImage(sessionId, file) {
        const formData = new FormData();
        formData.append('session_id', sessionId);
        if (file) {
            formData.append('file', file);
        }

        const res = await fetch(`${API_BASE}/chat/upload-image`, {
            method: 'POST',
            body: formData
        });
        if (!res.ok) throw new Error('Failed to upload defect photo');
        return res.json();
    },

    async getChatHistory(sessionId) {
        const res = await fetch(`${API_BASE}/chat/history/${encodeURIComponent(sessionId)}`);
        if (!res.ok) throw new Error('Failed to retrieve chat history');
        return res.json();
    },

    async escalateToHuman(sessionId, reason = 'Customer requested live specialist') {
        const res = await fetch(`${API_BASE}/chat/handover`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ session_id: sessionId, reason })
        });
        if (!res.ok) throw new Error('Failed to escalate to human agent');
        return res.json();
    },

    async sendAgentMessage(sessionId, agentId, agentName, message) {
        const res = await fetch(`${API_BASE}/chat/agent-message`, {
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
        const headers = await getAuthHeaders();
        const res = await fetch(`${API_BASE}/orders`, { headers });
        if (!res.ok) throw new Error('Failed to fetch orders');
        return res.json();
    },

    async getOrderDetail(orderId) {
        const headers = await getAuthHeaders();
        const res = await fetch(`${API_BASE}/orders/${encodeURIComponent(orderId)}`, { headers });
        if (!res.ok) throw new Error('Failed to fetch order details');
        return res.json();
    },

    // ── Claims & Agent Endpoints ───────────────────────────────────────────────
    async getClaims(status = 'flagged') {
        const headers = await getAuthHeaders();
        const res = await fetch(`${API_BASE}/agent/claims?status=${encodeURIComponent(status)}`, { headers });
        if (!res.ok) throw new Error('Failed to fetch claims queue');
        return res.json();
    },

    async getClaimContext(claimId) {
        const headers = await getAuthHeaders();
        const res = await fetch(`${API_BASE}/agent/claims/${claimId}/context`, { headers });
        if (!res.ok) throw new Error('Failed to fetch claim transcript context');
        return res.json();
    },

    async resolveClaim(claimId, action, agentId = 'ag_101', agentNotes = '') {
        const headers = await getAuthHeaders();
        const res = await fetch(`${API_BASE}/agent/claims/${claimId}/resolve`, {
            method: 'POST',
            headers,
            body: JSON.stringify({ action, agent_id: agentId, agent_notes: agentNotes })
        });
        if (!res.ok) throw new Error('Failed to resolve claim');
        return res.json();
    },

    async lockClaim(claimId, agentId = 'ag_101', agentName = 'Specialist') {
        const headers = await getAuthHeaders();
        const res = await fetch(`${API_BASE}/agent/claims/${claimId}/lock`, {
            method: 'POST',
            headers,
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
        const headers = await getAuthHeaders();
        const res = await fetch(`${API_BASE}/agent/claims/${claimId}/unlock`, {
            method: 'POST',
            headers,
            body: JSON.stringify({ agent_id: agentId })
        });
        if (!res.ok) throw new Error('Failed to release claim lock');
        return res.json();
    },


    async resetClaimsQueue() {
        const headers = await getAuthHeaders();
        const res = await fetch(`${API_BASE}/agent/reset-queue`, {
            method: 'POST',
            headers
        });
        if (!res.ok) throw new Error('Failed to reset claims queue');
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
        const headers = await getAuthHeaders();
        const res = await fetch(`${API_BASE}/admin/analytics`, { headers });
        if (!res.ok) throw new Error('Failed to fetch analytics');
        return res.json();
    },

    async adminGetAgents() {
        const headers = await getAuthHeaders();
        const res = await fetch(`${API_BASE}/admin/agents`, { headers });
        if (!res.ok) throw new Error('Failed to fetch agents');
        return res.json();
    },

    async adminInviteAgent(email, full_name = '', role = 'agent', redirect_to = `${window.location.origin}/accept-invite`) {
        const headers = await getAuthHeaders();
        const res = await fetch(`${API_BASE}/admin/agents/invite`, {
            method: 'POST',
            headers,
            body: JSON.stringify({ email, full_name, role, redirect_to })
        });
        if (!res.ok) throw new Error('Failed to invite/convert staff member');
        return res.json();
    },

    async adminDeleteAgent(agentId) {
        const headers = await getAuthHeaders();
        const res = await fetch(`${API_BASE}/admin/agents/${encodeURIComponent(agentId)}`, {
            method: 'DELETE',
            headers
        });
        if (!res.ok) throw new Error('Failed to delete staff member');
        return res.json();
    },

    async adminToggleAgent(agentId, is_active) {
        const headers = await getAuthHeaders();
        const res = await fetch(`${API_BASE}/admin/agents/${agentId}/status`, {
            method: 'PATCH',
            headers,
            body: JSON.stringify({ is_active })
        });
        if (!res.ok) throw new Error('Failed to update agent status');
        return res.json();
    },

    async adminUpdateAgentRole(agentId, role) {
        const headers = await getAuthHeaders();
        const res = await fetch(`${API_BASE}/admin/agents/${encodeURIComponent(agentId)}/role`, {
            method: 'PATCH',
            headers,
            body: JSON.stringify({ role })
        });
        if (!res.ok) {
            const err = await res.json().catch(() => ({ detail: 'Failed to update staff role' }));
            throw new Error(err.detail || 'Failed to update staff role');
        }
        return res.json();
    },

    async adminGetPolicies() {
        const headers = await getAuthHeaders();
        const res = await fetch(`${API_BASE}/admin/policies`, { headers });
        if (!res.ok) throw new Error('Failed to fetch policies');
        return res.json();
    },

    async adminUpdatePolicy(key, value, description = '') {
        const headers = await getAuthHeaders();
        const res = await fetch(`${API_BASE}/admin/policies/${encodeURIComponent(key)}`, {
            method: 'PUT',
            headers,
            body: JSON.stringify({ key, value, description })
        });
        if (!res.ok) throw new Error('Failed to update policy');
        return res.json();
    },

    async adminGetProducts() {
        const headers = await getAuthHeaders();
        const res = await fetch(`${API_BASE}/admin/products`, { headers });
        if (!res.ok) throw new Error('Failed to fetch products');
        return res.json();
    },

    async adminCreateProduct(product) {
        const headers = await getAuthHeaders();
        const res = await fetch(`${API_BASE}/admin/products`, {
            method: 'POST',
            headers,
            body: JSON.stringify(product)
        });
        if (!res.ok) throw new Error('Failed to create product');
        return res.json();
    },

    async adminGetAuditLogs(limit = 100) {
        const headers = await getAuthHeaders();
        const res = await fetch(`${API_BASE}/admin/audit-logs?limit=${limit}`, { headers });
        if (!res.ok) throw new Error('Failed to fetch audit logs');
        return res.json();
    },

    async adminGetAILogs(limit = 100) {
        const headers = await getAuthHeaders();
        const res = await fetch(`${API_BASE}/admin/ai-call-logs?limit=${limit}`, { headers });
        if (!res.ok) throw new Error('Failed to fetch AI call logs');
        return res.json();
    },

    async rateAgent(claimId, agentId, customerId, rating, comment = '') {
        const res = await fetch(`${API_BASE}/chat/rate-agent`, {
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
        const headers = await getAuthHeaders();
        const res = await fetch(`${API_BASE}/admin/agent-ratings`, { headers });
        if (!res.ok) throw new Error('Failed to fetch agent ratings');
        return res.json();
    },
};

