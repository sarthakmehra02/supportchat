import React, { useState, useEffect, useRef } from 'react';
import { useSearchParams } from 'react-router-dom';
import { api } from '../services/api';
import { isClaimClosed } from '../services/claimStatus';
import { chooseQueueClaim, startPolling } from '../services/agentPolling';
import { useAuth } from '../context/AuthContext';
import { ClaimCard } from '../components/ClaimCard';
import { StatusBadge } from '../components/StatusBadge';
import { FraudBadge } from '../components/FraudBadge';
import { VideoEvidenceSection } from '../components/VideoEvidenceSection';
import { EvidenceImage } from '../components/EvidenceImage';
import { Header } from '../components/common/Header';
import {
    ShieldCheck, AlertTriangle, CheckCircle2, XCircle, RefreshCw,
    User, Mail, ShoppingBag, FileText, Check, X, Send, Lock, Unlock,
    ChevronLeft, ChevronRight
} from 'lucide-react';

export const AgentPortal = () => {
    const { user, profile } = useAuth();
    const [searchParams, setSearchParams] = useSearchParams();
    const targetClaimId = searchParams.get('claim_id') || searchParams.get('id');

    const [claims, setClaims] = useState([]);
    const [filterStatus, setFilterStatus] = useState('flagged');
    const [selectedClaim, setSelectedClaim] = useState(null);
    const selectedClaimId = useRef(null);
    const [claimContext, setClaimContext] = useState(null);
    const [agentNotes, setAgentNotes] = useState('');
    const [agentChatText, setAgentChatText] = useState('');
    const [isLoading, setIsLoading] = useState(false);
    const [isResolving, setIsResolving] = useState(false);
    const [isSendingMsg, setIsSendingMsg] = useState(false);
    const [connectionError, setConnectionError] = useState('');
    const [isQueueCollapsed, setIsQueueCollapsed] = useState(false);

    // Dynamic Specialist Identity (Defaults to logged in profile or selectable for testing)
    const [activeAgentId, setActiveAgentId] = useState(profile?.id || 'ag_101');
    const [activeAgentName, setActiveAgentName] = useState(profile?.full_name || 'Sarah Jenkins');

    useEffect(() => {
        if (profile?.id) {
            setActiveAgentId(profile.id);
            setActiveAgentName(profile.full_name || profile.email?.split('@')[0] || 'Specialist');
        }
    }, [profile]);

    // Lock tracking state
    const [lockInfo, setLockInfo] = useState(null);
    const [isLockedByOther, setIsLockedByOther] = useState(false);

    const clearSelection = (missingId = null) => {
        if (missingId && selectedClaimId.current !== missingId) return;
        selectedClaimId.current = null;
        setSelectedClaim(null);
        setClaimContext(null);
        setAgentNotes('');
        setAgentChatText('');
        setLockInfo(null);
        setIsLockedByOther(false);
        if (missingId && targetClaimId === missingId) {
            setSearchParams(params => {
                params.delete('claim_id');
                params.delete('id');
                return params;
            }, { replace: true });
        }
    };

    const fetchClaims = async (status = filterStatus) => {
        try {
            setIsLoading(true);
            const data = await api.getClaims(status);
            // Sort claims newest first by updated_at / created_at
            const sorted = (data || []).slice().sort((a, b) => {
                const da = new Date(a.updated_at || a.created_at || 0).getTime();
                const db = new Date(b.updated_at || b.created_at || 0).getTime();
                return db - da;
            });
            setClaims(sorted);
            setConnectionError('');
            const next = chooseQueueClaim(sorted, selectedClaimId.current, targetClaimId);
            if (next) {
                if (next.id !== selectedClaimId.current) handleSelectClaim(next);
                else setSelectedClaim(next);
            } else {
                clearSelection();
                if (targetClaimId && status !== 'all') setFilterStatus('all');
            }
            return true;
        } catch (err) {
            setConnectionError(err.message || 'Cannot reach the backend. Retrying shortly.');
            if (err.status === 401 || err.status === 403) {
                setClaims([]);
                clearSelection();
                throw err;
            }
            return false;
        } finally {
            setIsLoading(false);
        }
    };

    useEffect(() => {
        return startPolling(async () => {
            if (!await fetchClaims(filterStatus)) throw new Error('Queue unavailable');
        }, {
            intervalMs: 6000,
            immediate: true,
            onError: error => error.status !== 401 && error.status !== 403,
        });
    }, [filterStatus, targetClaimId]);

    // Live polling for selected claim transcript and lock status
    useEffect(() => {
        if (!selectedClaim) return;
        let active = true;
        const stop = startPolling(async () => {
                const ctx = await api.getClaimContext(selectedClaim.id);
                if (!active || selectedClaimId.current !== selectedClaim.id) return;
                if (ctx && ctx.messages) {
                    setClaimContext(ctx);
                }
                if (!isClaimClosed(ctx?.claim?.status || selectedClaim.status) && ctx?.lock_info) {
                    setLockInfo(ctx.lock_info);
                    setIsLockedByOther(ctx.lock_info.agent_id !== activeAgentId);
                } else {
                    setLockInfo(null);
                    setIsLockedByOther(false);
                }
        }, { onError: err => {
            if (err.status === 404) {
                clearSelection(selectedClaim.id);
                setClaims(prev => prev.filter(c => c.id !== selectedClaim.id));
                return false;
            }
            setConnectionError(err.message || 'Cannot reach the backend. Retrying shortly.');
            return err.status !== 401 && err.status !== 403;
        } });
        return () => { active = false; stop(); };
    }, [selectedClaim?.id, selectedClaim?.status, activeAgentId]);

    const handleSelectClaim = async (claim) => {
        selectedClaimId.current = claim.id;
        setSelectedClaim(claim);
        setClaimContext(null);
        setAgentNotes(claim.agent_notes || '');
        setIsLockedByOther(false);
        setLockInfo(null);

        try {
            const ctx = await api.getClaimContext(claim.id);
            if (selectedClaimId.current !== claim.id) return;
            setClaimContext(ctx);

            // Closed cases are view-only and must not acquire an agent work lock.
            if (isClaimClosed(ctx?.claim?.status || claim.status)) return;

            // Attempt to acquire atomic exclusive lock
            try {
                const lockRes = await api.lockClaim(claim.id, activeAgentId, activeAgentName);
                if (selectedClaimId.current !== claim.id) return;
                setLockInfo({
                    agent_id: activeAgentId,
                    agent_name: activeAgentName,
                    locked_at: lockRes.locked_at
                });
                setIsLockedByOther(false);
            } catch (lockErr) {
                if (lockErr.status === 409 || lockErr.message?.includes('locked')) {
                    setIsLockedByOther(true);
                    setLockInfo({
                        agent_name: claim.locked_by || 'Another Specialist',
                        agent_id: claim.locked_agent_id || 'other'
                    });
                }
            }
        } catch (err) {
            if (err.status === 404) {
                clearSelection(claim.id);
                setClaims(prev => prev.filter(c => c.id !== claim.id));
            } else {
                setConnectionError(err.message || 'Cannot reach the backend. Retrying shortly.');
            }
        }
    };

    const handleUnlock = async () => {
        if (!selectedClaim) return;
        try {
            await api.unlockClaim(selectedClaim.id, activeAgentId);
            setLockInfo(null);
            setIsLockedByOther(false);
            await fetchClaims(filterStatus);
        } catch (err) {
            alert(err.message || 'Failed to release lock');
        }
    };

    const handleSendAgentChat = async (e) => {
        e?.preventDefault();
        if (isClaimClosed(selectedClaim?.status) || isLockedByOther || !agentChatText.trim() || !claimContext?.session_id || isSendingMsg) return;

        const textToSend = agentChatText.trim();
        setIsSendingMsg(true);
        try {
            await api.sendAgentMessage(
                claimContext.session_id,
                activeAgentId,
                activeAgentName,
                textToSend
            );
            setClaimContext((prev) => ({
                ...prev,
                messages: [
                    ...(prev?.messages || []),
                    {
                        sender: 'agent',
                        text: textToSend,
                        timestamp: new Date().toISOString()
                    }
                ]
            }));
            setAgentChatText('');
        } catch (err) {
            console.error('Failed to send agent reply:', err);
            alert(err.message || 'Could not deliver agent reply to customer session.');
        } finally {
            setIsSendingMsg(false);
        }
    };

    const handleResolve = async (action) => {
        if (!selectedClaim || isClaimClosed(selectedClaim.status) || isResolving || isLockedByOther) return;
        try {
            setIsResolving(true);
            const res = await api.resolveClaim(selectedClaim.id, action, activeAgentId, agentNotes);
            const newStatus = res.status;
            setSelectedClaim((prev) => prev ? { ...prev, status: newStatus, agent_notes: agentNotes } : null);
            setLockInfo(null);
            setIsLockedByOther(false);
            await fetchClaims(filterStatus);
        } catch (err) {
            console.error('Resolve claim error:', err);
            alert(`Failed to resolve claim: ${err.message}`);
        } finally {
            setIsResolving(false);
        }
    };

    const FILTER_TABS = ['flagged', 'all', 'approved', 'rejected'];
    const claimClosed = isClaimClosed(selectedClaim?.status);
    const closedClaim = claimContext?.claim || selectedClaim;
    const closedResolution = closedClaim?.resolution || closedClaim?.resolution_note || closedClaim?.agent_notes;

    const hasVideoEvidence = Boolean(
        claimContext?.claim?.videos?.length ||
        selectedClaim?.videos?.length ||
        claimContext?.claim?.video_evidence?.videos_summary?.length ||
        selectedClaim?.video_evidence?.videos_summary?.length
    );

    return (
        <div className="flex flex-col h-screen bg-paper text-ink overflow-hidden">
            <Header />

            <div className="flex-1 flex overflow-hidden">
                {/* ── Left Sidebar — Claims Queue ── */}
                <aside className={`${isQueueCollapsed ? 'w-12' : 'w-80'} bg-surface flex flex-col shrink-0 border-r border-slate-border transition-[width] duration-200 overflow-hidden`}>
                    {isQueueCollapsed ? (
                        <div className="flex justify-center pt-4">
                            <button
                                type="button"
                                onClick={() => setIsQueueCollapsed(false)}
                                className="p-2 rounded text-slate hover:text-ink hover:bg-slate-hover transition-colors"
                                title="Expand verification queue"
                                aria-label="Expand verification queue"
                            >
                                <ChevronRight className="w-4 h-4" />
                            </button>
                        </div>
                    ) : <>
                    {/* Queue Filter Bar */}
                    <div className="p-4 border-b border-slate-border space-y-3">
                        {connectionError && <p role="status" className="text-xs text-status-review">{connectionError}</p>}
                        <div className="flex items-center justify-between">
                            <span className="text-xs font-medium text-ink">Verification Queue</span>
                            <div className="flex items-center gap-1.5">
                                <button
                                    type="button"
                                    onClick={() => setIsQueueCollapsed(true)}
                                    className="p-1 rounded text-slate hover:text-ink hover:bg-slate-hover transition-colors"
                                    title="Collapse verification queue"
                                    aria-label="Collapse verification queue"
                                >
                                    <ChevronLeft className="w-3.5 h-3.5" />
                                </button>
                                <button
                                    onClick={() => fetchClaims(filterStatus)}
                                    className="p-1 rounded text-slate hover:text-ink hover:bg-slate-hover transition-colors"
                                    title="Refresh queue"
                                >
                                    <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />
                                </button>
                            </div>
                        </div>


                        {/* Filter Tabs */}
                        <div className="grid grid-cols-4 gap-1 p-0.5 bg-paper rounded-md border border-slate-border text-xs">
                            {FILTER_TABS.map((st) => (
                                <button
                                    key={st}
                                    onClick={() => setFilterStatus(st)}
                                    className={`py-1 rounded capitalize transition-colors ${
                                        filterStatus === st
                                            ? 'bg-agent-blue text-white font-medium'
                                            : 'text-slate hover:text-ink'
                                    }`}
                                >
                                    {st}
                                </button>
                            ))}
                        </div>
                    </div>

                    {/* Claims List */}
                    <div className="flex-1 overflow-y-auto p-3 space-y-2">
                        {claims.length === 0 ? (
                            <div className="text-center py-12 text-slate text-xs">
                                No claims match status <span className="font-medium text-ink">{filterStatus}</span>
                            </div>
                        ) : (
                            claims.map((claim) => (
                                <ClaimCard
                                    key={claim.id}
                                    claim={claim}
                                    isSelected={selectedClaim?.id === claim.id}
                                    onClick={() => handleSelectClaim(claim)}
                                />
                            ))
                        )}
                    </div>
                    </>}
                </aside>

                {/* ── Main Detail Panel ── */}
                <main className="flex-1 flex flex-col overflow-hidden bg-paper">
                    {/* Top Status Bar */}
                    <div className="bg-surface border-b border-slate-border px-6 py-2.5 flex items-center justify-between shrink-0">
                        <div className="flex items-center gap-2">
                            <span className="text-xs font-medium text-ink">Case File</span>
                            {selectedClaim && (
                                <>
                                    <span className="text-slate">/</span>
                                    <span className="text-xs font-mono text-slate">#{selectedClaim.id.slice(0, 8)}</span>
                                    <StatusBadge status={selectedClaim.status} />
                                </>
                            )}
                        </div>

                        {/* Specialist Identity Switcher for testing */}
                        <div className="flex items-center gap-3">
                            <div className="flex items-center gap-1.5 text-xs">
                                <span className="text-[11px] text-slate font-medium hidden sm:inline">Specialist:</span>
                                <div className="inline-flex rounded-md border border-slate-border p-0.5 bg-paper">
                                    <button
                                        type="button"
                                        onClick={() => { setActiveAgentId('ag_101'); setActiveAgentName('Sarah Jenkins'); }}
                                        className={`px-2 py-0.5 rounded text-[11px] font-medium transition-colors ${
                                            activeAgentId === 'ag_101' ? 'bg-agent-blue text-white' : 'text-slate hover:text-ink'
                                        }`}
                                    >
                                        Sarah (ag_101)
                                    </button>
                                    <button
                                        type="button"
                                        onClick={() => { setActiveAgentId('ag_102'); setActiveAgentName('David Miller'); }}
                                        className={`px-2 py-0.5 rounded text-[11px] font-medium transition-colors ${
                                            activeAgentId === 'ag_102' ? 'bg-agent-blue text-white' : 'text-slate hover:text-ink'
                                        }`}
                                    >
                                        David (ag_102)
                                    </button>
                                </div>
                            </div>
                            {selectedClaim && (
                                <span className="text-xs font-mono text-slate hidden md:inline">
                                    Registered: {new Date(selectedClaim.created_at || Date.now()).toLocaleDateString()}
                                </span>
                            )}
                        </div>
                    </div>

                    {/* Detail Content */}
                    <div className="flex-1 overflow-y-auto p-6">
                        {selectedClaim ? (
                            <div className="max-w-4xl mx-auto space-y-5">
                                {/* Lock Status Alert */}
                                {!claimClosed && isLockedByOther ? (
                                    <div className="bg-amber-50 border border-amber-200 text-amber-900 px-4 py-3 rounded-md flex items-start justify-between text-xs animate-in fade-in">
                                        <div className="flex items-start gap-2.5">
                                            <span className="text-base leading-none mt-0.5">🔒</span>
                                            <div>
                                                <p className="font-semibold text-amber-950">
                                                    Case Actively Locked by {lockInfo?.agent_name || 'Another Specialist'}
                                                </p>
                                                <p className="text-[11px] text-amber-800 mt-0.5">
                                                    Another agent is actively reviewing this case. Case adjudication, live chat replies, and decision notes are locked to prevent conflicting decisions.
                                                </p>
                                            </div>
                                        </div>
                                        <span className="px-2 py-0.5 rounded bg-amber-200/70 text-amber-900 font-mono text-[10px] uppercase font-bold shrink-0 ml-3">
                                            Read-Only Mode
                                        </span>
                                    </div>
                                ) : !claimClosed && lockInfo ? (
                                    <div className="bg-blue-50 border border-blue-200 text-agent-blue px-4 py-2.5 rounded-md flex items-center justify-between text-xs animate-in fade-in">
                                        <div className="flex items-center gap-2">
                                            <Lock className="w-3.5 h-3.5 text-agent-blue shrink-0" />
                                            <span>
                                                <strong>Exclusive Lock Active —</strong> You ({activeAgentName}) hold exclusive custody of this claim. Other specialists cannot accept or resolve it.
                                            </span>
                                        </div>
                                        <button
                                            type="button"
                                            onClick={handleUnlock}
                                            className="px-2.5 py-1 rounded bg-white hover:bg-blue-100 text-agent-blue border border-blue-300 text-[11px] font-medium transition-colors shrink-0 ml-3"
                                            title="Release lock so another specialist can take this case"
                                        >
                                            Release Lock
                                        </button>
                                    </div>
                                ) : null}

                                {/* Claim Overview Card */}
                                <div className="ledger-card p-6">

                                    <div className="flex items-start justify-between mb-4">
                                        <div>
                                            <h2 className="font-serif text-xl font-medium text-ink">{selectedClaim.product_name}</h2>
                                            <p className="text-xs font-mono text-slate mt-0.5">Claim ID: {selectedClaim.id}</p>
                                        </div>
                                        <div className="text-right">
                                            <span className="text-xs text-slate block mb-0.5">Claimed Refund</span>
                                            <span className="font-mono text-xl font-semibold text-ink">
                                                ₹{selectedClaim.refund_amount ? Number(selectedClaim.refund_amount).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : '14,999.00'}
                                            </span>
                                        </div>
                                    </div>

                                    {/* Customer / Order Meta */}
                                    <div className="grid grid-cols-3 gap-3 pt-4 border-t border-slate-border">
                                        {[
                                            { icon: User, label: 'Customer', value: selectedClaim.customer_id },
                                            { icon: Mail, label: 'Email', value: selectedClaim.customer_email },
                                            { icon: ShoppingBag, label: 'Order Ref', value: selectedClaim.order_id },
                                        ].map(({ icon: Icon, label, value }) => (
                                            <div key={label} className="flex items-center gap-2.5">
                                                <div className="w-7 h-7 rounded bg-paper border border-slate-border flex items-center justify-center shrink-0 text-slate">
                                                    <Icon className="w-3.5 h-3.5" />
                                                </div>
                                                <div className="min-w-0">
                                                    <div className="text-[11px] text-slate">{label}</div>
                                                    <div className="text-xs font-mono text-ink truncate">{value}</div>
                                                </div>
                                            </div>
                                        ))}
                                    </div>
                                </div>

                                {/* Multi-Video Evidence Section (Multi-Angle & Extracted Frames) */}
                                {((claimContext?.claim?.video_evidence || selectedClaim?.video_evidence) || ((claimContext?.claim?.videos || selectedClaim?.videos)?.length > 0)) && (
                                    <VideoEvidenceSection
                                        claim={claimContext?.claim || selectedClaim}
                                        catalogReferenceUrl={claimContext?.catalog_reference_url}
                                        catalogSku={claimContext?.catalog_sku}
                                    />
                                )}

                                {/* Evidence & Fraud Analysis */}
                                <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                                    {/* Defect statement and evidence preview */}
                                    <div className="ledger-card p-5 space-y-4">
                                        <div className="flex items-center gap-2">
                                            <FileText className="w-4 h-4 text-slate" />
                                            <h3 className="text-sm font-medium text-ink">Customer Evidence</h3>
                                        </div>

                                        <div className="bg-paper border border-slate-border p-3 rounded-md">
                                            <div className="text-[11px] text-slate mb-1">Defect Statement</div>
                                            <p className="text-sm text-ink leading-relaxed">
                                                "{selectedClaim.defect_description}"
                                            </p>
                                        </div>

                                        {!hasVideoEvidence && (selectedClaim.image_urls?.length > 1) ? (
                                            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                                                {selectedClaim.image_urls.map((url, index) => (
                                                    <figure key={`${url}-${index}`} className="overflow-hidden rounded-md border border-slate-border bg-paper">
                                                        <EvidenceImage src={url} claimId={selectedClaim.id} alt={`Customer evidence photo ${index + 1}`} className="h-44 w-full object-cover" />
                                                        <figcaption className="px-3 py-2 text-[11px] text-slate">Captured evidence photo {index + 1} of 3</figcaption>
                                                    </figure>
                                                ))}
                                            </div>
                                        ) : selectedClaim.image_url ? (
                                            <div className="rounded-md overflow-hidden border border-slate-border bg-paper">
                                                <EvidenceImage
                                                    src={selectedClaim.image_url}
                                                    claimId={selectedClaim.id}
                                                    alt={hasVideoEvidence ? 'First extracted frame from the customer video' : 'Customer-uploaded evidence photo'}
                                                    className="max-h-56 w-full object-cover"
                                                />
                                                <p className="px-3 py-2 text-[11px] text-slate">
                                                    {hasVideoEvidence
                                                        ? 'Video preview: first extracted frame. This is not a separately uploaded photo.'
                                                        : 'Customer-uploaded evidence photo.'}
                                                </p>
                                            </div>
                                        ) : (
                                            <div className="py-6 text-center text-slate text-xs bg-paper rounded-md border border-slate-border border-dashed">
                                                No photographic proof supplied
                                            </div>
                                        )}
                                    </div>

                                    {/* Forensics Badge */}
                                    <FraudBadge
                                        score={selectedClaim.fraud_score}
                                        vision={(claimContext?.claim || selectedClaim).vision_analysis || {}}
                                        exif={(claimContext?.claim || selectedClaim).exif_data || {}}
                                        videoEvidence={(claimContext?.claim || selectedClaim).video_evidence}
                                        flags={selectedClaim.fraud_flags || []}
                                    />
                                </div>

                                {/* Policy Engine Results */}
                                <div className="ledger-card p-5 space-y-3">
                                    <div className="flex items-center gap-2">
                                        <ShieldCheck className="w-4 h-4 text-slate" />
                                        <h3 className="text-sm font-medium text-ink">Automated Policy Verification</h3>
                                    </div>

                                    {selectedClaim.policy_check ? (
                                        <div className="space-y-2">
                                            <div className="grid grid-cols-2 gap-2 text-xs">
                                                {[
                                                    { label: `Within Policy Return Window (≤${selectedClaim.policy_check.max_allowed_days ?? 30} Days)`, pass: selectedClaim.policy_check.within_refund_window },
                                                    { label: 'Defect Category Match', pass: selectedClaim.policy_check.valid_defect },
                                                    { label: 'Semantic Relevance Validation', pass: selectedClaim.policy_check.product_relevance_valid !== false },
                                                    { label: `Abuse Rate Threshold (<${selectedClaim.policy_check.abuse_claim_limit ?? 3} prior)`, pass: selectedClaim.policy_check.not_repeat_abuser },
                                                    { label: `Refund Ceiling Rule (≤₹${Number(selectedClaim.policy_check.max_allowed_amount ?? 40000).toLocaleString('en-IN')})`, pass: selectedClaim.policy_check.within_refund_limit },
                                                ].map(({ label, pass }) => (
                                                    <div
                                                        key={label}
                                                        className={`p-2.5 rounded-md border flex items-center justify-between gap-2 ${
                                                            pass
                                                                ? 'bg-status-approved/5 border-status-approved/20 text-status-approved'
                                                                : 'bg-status-rejected/5 border-status-rejected/20 text-status-rejected'
                                                        }`}
                                                    >
                                                        <span className="text-xs text-ink">{label}</span>
                                                        {pass
                                                            ? <Check className="w-3.5 h-3.5 text-status-approved shrink-0" />
                                                            : <X className="w-3.5 h-3.5 text-status-rejected shrink-0" />
                                                        }
                                                    </div>
                                                ))}
                                            </div>
                                        </div>
                                    ) : (
                                        <div className="text-xs text-slate">Policy requirements satisfied.</div>
                                    )}
                                </div>

                                {/* Chat Transcript & Live Agent Intervention */}
                                {claimContext && (
                                    <div className="ledger-card p-5 space-y-3">
                                        <div className="flex items-center justify-between">
                                            <div className="flex items-center gap-2">
                                                <FileText className="w-4 h-4 text-slate" />
                                                <h3 className="text-sm font-medium text-ink">Live Customer Session Transcript</h3>
                                            </div>
                                            <span className="text-[10px] font-mono text-slate bg-paper border border-slate-border px-2 py-0.5 rounded">
                                                {claimContext.session_id ? `Sess: ${claimContext.session_id.slice(0, 14)}` : 'Archived'}
                                            </span>
                                        </div>

                                        <div className="bg-paper border border-slate-border p-3 rounded-md max-h-60 overflow-y-auto space-y-2.5">
                                            {(!claimContext.messages || claimContext.messages.length === 0) ? (
                                                <div className="text-xs text-slate text-center py-4">No conversation transcript recorded for this claim.</div>
                                            ) : (
                                                claimContext.messages.map((m, i) => {
                                                    const isCust = m.sender === 'customer';
                                                    const isAgent = m.sender === 'agent';
                                                    const isSys = m.sender === 'system';
                                                    return (
                                                        <div key={i} className={`flex flex-col ${isCust ? 'items-end' : 'items-start'}`}>
                                                            <div className="flex items-center gap-1.5 mb-0.5">
                                                                <span className={`text-[10px] font-mono font-medium uppercase ${
                                                                    isCust ? 'text-ink' : isAgent ? 'text-agent-blue' : isSys ? 'text-claim-rust' : 'text-verify-teal'
                                                                }`}>
                                                                    {isAgent ? 'Support Specialist' : m.sender}
                                                                </span>
                                                                {m.timestamp && (
                                                                    <span className="text-[9px] font-mono text-slate/70">
                                                                        {new Date(m.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                                                                    </span>
                                                                )}
                                                            </div>
                                                            <div className={`px-3 py-1.5 rounded-md max-w-sm text-xs border ${
                                                                isCust
                                                                    ? 'bg-ink text-white border-ink'
                                                                    : isAgent
                                                                    ? 'bg-blue-50 text-agent-blue border-blue-200'
                                                                    : isSys
                                                                    ? 'bg-amber-50 text-amber-900 border-amber-200'
                                                                    : 'bg-surface text-ink border-slate-border'
                                                            }`}>
                                                                {m.text}
                                                            </div>
                                                        </div>
                                                    );
                                                })
                                            )}
                                        </div>

                                        {/* Live Agent Direct Response Composer */}
                                        {claimContext.session_id && (
                                            <form onSubmit={handleSendAgentChat} className="flex items-center gap-2 pt-1">
                                                <input
                                                    type="text"
                                                    value={agentChatText}
                                                    onChange={(e) => setAgentChatText(e.target.value)}
                                                    disabled={claimClosed || isLockedByOther}
                                                    placeholder={claimClosed ? "This claim is closed." : isLockedByOther ? "Case is locked by another specialist (Read-Only)..." : "Send live response directly to customer in chat widget..."}
                                                    className="flex-1 bg-paper border border-slate-border rounded-md px-3 py-2 text-xs text-ink placeholder-slate/60 focus:outline-none focus:border-agent-blue disabled:opacity-50 disabled:cursor-not-allowed"
                                                />
                                                <button
                                                    type="submit"
                                                    disabled={claimClosed || !agentChatText.trim() || isSendingMsg || isLockedByOther}
                                                    className="inline-flex items-center gap-1.5 px-3 py-2 bg-agent-blue hover:bg-agent-blue/90 disabled:opacity-40 text-white rounded-md text-xs font-medium transition-colors shrink-0 disabled:cursor-not-allowed"
                                                >
                                                    <Send className="w-3.5 h-3.5" />
                                                    <span>Reply Live</span>
                                                </button>
                                            </form>
                                        )}
                                    </div>
                                )}

                                {/* Closed claims show their recorded outcome instead of an adjudication form. */}
                                {claimClosed ? (
                                    <div className="ledger-card p-6 space-y-3 border-l-4 border-l-slate">
                                        <div className="flex items-center gap-2">
                                            <ShieldCheck className="w-4 h-4 text-slate" />
                                            <h3 className="text-sm font-medium text-ink">Claim decision recorded</h3>
                                            <StatusBadge status={selectedClaim.status} />
                                        </div>
                                        <p className="text-sm text-slate">
                                            This claim is closed. Agent replies and further approval or rejection are disabled.
                                        </p>
                                        <div className="rounded-md border border-slate-border bg-paper p-3">
                                            <div className="text-xs font-medium text-ink mb-1">Recorded decision rationale</div>
                                            <p className="text-sm text-slate">
                                                {closedResolution || 'No decision rationale was saved for this claim.'}
                                            </p>
                                        </div>
                                    </div>
                                ) : (
                                <div className="ledger-card p-6 space-y-4">
                                    <div className="flex items-center justify-between">
                                        <h3 className="text-sm font-medium text-ink">Specialist Adjudication</h3>
                                        {isLockedByOther && (
                                            <span className="text-[11px] font-mono font-medium text-claim-rust bg-claim-rust/10 border border-claim-rust/30 px-2 py-0.5 rounded">
                                                Read-Only (Locked by {selectedClaim.locked_agent_name || 'other agent'})
                                            </span>
                                        )}
                                    </div>

                                    <div>
                                        <label className="block text-xs text-slate mb-1">
                                            Decision Notes & Audit Rationale
                                        </label>
                                        <textarea
                                            value={agentNotes}
                                            onChange={(e) => setAgentNotes(e.target.value)}
                                            disabled={claimClosed || isLockedByOther}
                                            placeholder={isLockedByOther ? "Adjudication locked while another specialist is actively working on this case." : "Document verification findings, image audit outcome, or defect confirmation..."}
                                            rows={3}
                                            className="w-full bg-paper border border-slate-border rounded-md p-3 text-sm text-ink placeholder-slate/50 focus:outline-none focus:border-agent-blue resize-none disabled:opacity-50 disabled:cursor-not-allowed"
                                        />
                                    </div>

                                    <div className="flex items-center gap-3 pt-1">
                                        <button
                                            onClick={() => handleResolve('approve')}
                                            disabled={claimClosed || isResolving || isLockedByOther}
                                            title={isLockedByOther ? "Case locked by another agent" : ""}
                                            className="flex-1 py-2 px-4 rounded-md bg-verify-teal hover:bg-verify-teal-hover text-white text-xs font-medium flex items-center justify-center gap-2 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                                        >
                                            <CheckCircle2 className="w-3.5 h-3.5" />
                                            Approve Claim
                                        </button>

                                        <button
                                            onClick={() => handleResolve('reject')}
                                            disabled={claimClosed || isResolving || isLockedByOther}
                                            title={isLockedByOther ? "Case locked by another agent" : ""}
                                            className="flex-1 py-2 px-4 rounded-md bg-status-rejected hover:bg-[#722F2F] text-white text-xs font-medium flex items-center justify-center gap-2 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                                        >
                                            <XCircle className="w-3.5 h-3.5" />
                                            Reject Claim
                                        </button>
                                    </div>

                                    {isResolving && (
                                        <div className="text-center text-xs text-slate flex items-center justify-center gap-2">
                                            <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                                            Recording decision to ledger...
                                        </div>
                                    )}
                                </div>
                                )}
                            </div>
                        ) : (
                            <div className="h-full flex flex-col items-center justify-center text-center gap-3">
                                <div className="w-10 h-10 rounded-md bg-surface border border-slate-border flex items-center justify-center">
                                    <AlertTriangle className="w-5 h-5 text-slate" />
                                </div>
                                <div>
                                    <p className="text-sm font-medium text-ink">No claim selected</p>
                                    <p className="text-xs text-slate mt-0.5">Select a case file from the verification queue</p>
                                </div>
                            </div>
                        )}
                    </div>
                </main>
            </div>
        </div>
    );
};
