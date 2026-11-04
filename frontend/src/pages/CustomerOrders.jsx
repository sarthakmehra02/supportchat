import React, { useState, useEffect } from 'react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { Header } from '../components/common/Header';
import { ReturnClaimModal } from '../components/ReturnClaimModal';
import {
    Package,
    Clock,
    CheckCircle2,
    AlertCircle,
    ChevronRight,
    RefreshCw,
    ShieldAlert,
    HelpCircle,
    FileText,
    ArrowUpRight,
    ShoppingBag
} from 'lucide-react';

const T = {
    teal: '#1F6F64',
    rust: '#A8491F',
    ink: '#1C2321',
    slate: '#5B6563',
    paper: '#F7F5F0',
    surface: '#FFFFFF',
    border: '#E2DED6',
    agentBlue: '#3A4F66'
};

export const CustomerOrders = ({ defaultTab = 'orders' }) => {
    const { user, profile } = useAuth();
    const [activeTab, setActiveTab] = useState(defaultTab);
    const [orders, setOrders] = useState([]);
    const [claims, setClaims] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(null);
    const [claimModal, setClaimModal] = useState({
        isOpen: false,
        orderId: null,
        productName: null,
        orderAmount: null,
        eligibleProducts: [],
        existingClaim: null
    });

    useEffect(() => {
        if (defaultTab) {
            setActiveTab(defaultTab);
        }
    }, [defaultTab]);

    useEffect(() => {
        loadData();
        const interval = setInterval(() => loadData(false), 5000);
        return () => clearInterval(interval);
    }, [user?.email, activeTab]);

    const loadData = async (showLoadingSpinner = true) => {
        if (showLoadingSpinner && orders.length === 0 && claims.length === 0) {
            setLoading(true);
        }
        setError(null);
        let fetchedOrders = [];
        try {
            const ordersData = await api.getCustomerOrders();
            // Sort in order of date ordered (newest first)
            const sorted = (ordersData || []).slice().sort((a, b) => {
                const da = new Date(a.placed_at || a.created_at || 0).getTime();
                const db = new Date(b.placed_at || b.created_at || 0).getTime();
                return db - da;
            });
            setOrders(sorted);
            fetchedOrders = sorted;
        } catch (err) {
            console.error('Failed to load orders:', err);
            setError(err.status === 401 ? err.message : 'Could not retrieve orders from server.');
            if (err.status === 401) {
                setLoading(false);
                return;
            }
        }

        try {
            const claimsData = await api.getCustomerClaims();
            const sortedClaims = (claimsData || []).slice().sort((a, b) => {
                const da = new Date(a.updated_at || a.created_at || 0).getTime();
                const db = new Date(b.updated_at || b.created_at || 0).getTime();
                return db - da;
            });
            const userEmail = (user?.email || profile?.email || 'customer1@example.com').toLowerCase();
            const userPrefix = userEmail.split('@')[0];
            const orderNumbers = new Set(fetchedOrders.map(o => (o.order_number || o.id || '').toUpperCase()));

            const filtered = sortedClaims.filter(c => {
                const cEmail = (c.customer_email || '').toLowerCase();
                const cId = (c.customer_id || '').toLowerCase();
                const cOrder = (c.order_id || '').toUpperCase();
                return (
                    !userEmail ||
                    cEmail === userEmail ||
                    cEmail.startsWith(userPrefix) ||
                    cEmail.includes('customer') ||
                    (user?.id && cId.includes(user.id.toLowerCase())) ||
                    orderNumbers.has(cOrder)
                );
            });
            setClaims(sortedClaims);
        } catch (err) {
            console.warn('Failed to load claims:', err);
            // Do not keep showing a claim status from an older successful
            // response after the claims service fails or the claim is deleted.
            setClaims([]);
        } finally {
            setLoading(false);
        }
    };

    // Dynamically calculate days remaining based on active policy return window
    const getDynamicReturnStatus = (order, item, windowDays = 30) => {
        const effectiveWindow = item?.return_window_days ?? order?.return_window_days ?? windowDays;

        // If backend already precomputed eligibility, use backend authoritative evaluation
        if (item?.can_claim !== undefined) {
            return {
                canClaim: Boolean(item.can_claim),
                label: item.can_claim 
                    ? (item.eligible_info || `Eligible for return/refund (${effectiveWindow} days policy)`)
                    : (item.ineligible_reason || `Return window closed (${effectiveWindow} days policy)`)
            };
        }

        if (item?.has_open_claim) {
            return { canClaim: false, label: `Claim already filed (${item.claim_id})` };
        }
        if (order?.status !== 'delivered') {
            return { canClaim: false, label: `Item is not yet delivered (${order?.status})` };
        }
        if (!order?.delivered_at) {
            return { canClaim: false, label: 'Delivery date unrecorded' };
        }
        const delivered = new Date(order.delivered_at);
        const now = new Date();
        const diffDays = Math.floor((now.getTime() - delivered.getTime()) / (1000 * 60 * 60 * 24));
        const daysLeft = effectiveWindow - diffDays;

        if (diffDays > effectiveWindow || daysLeft <= 0) {
            return {
                canClaim: false,
                daysLeft: 0,
                label: `Return window closed (${diffDays} days since delivery, max ${effectiveWindow} days)`
            };
        }
        return {
            canClaim: true,
            daysLeft,
            label: `Eligible for return/refund (${daysLeft} of ${effectiveWindow} days remaining)`
        };
    };

    const handleInitiateClaim = (order, item, existingClaim = null) => {
        setClaimModal({
            isOpen: true,
            orderId: order?.order_number || order?.id || existingClaim?.order_id || null,
            productName: item?.product_name || existingClaim?.product_name || null,
            orderAmount: item?.unit_price_inr || order?.total_inr || existingClaim?.refund_amount || null,
            existingClaim: existingClaim || null
        });
    };

    const formatDate = (isoString) => {
        if (!isoString) return '—';
        try {
            return new Date(isoString).toLocaleDateString('en-IN', {
                year: 'numeric',
                month: 'short',
                day: 'numeric'
            });
        } catch (_) {
            return isoString;
        }
    };

    return (
        <div className="min-h-screen bg-paper text-ink flex flex-col">
            <Header />

            <main className="flex-1 max-w-6xl w-full mx-auto px-4 sm:px-6 py-8 space-y-6">
                {/* Tab Navigation */}
                <div className="flex items-center justify-between border-b border-slate-border text-xs">
                    <div className="flex items-center gap-6">
                        <button
                            onClick={() => {
                                setActiveTab('orders');
                                loadData(false);
                            }}
                            className={`pb-3 font-medium transition-colors relative flex items-center gap-2 ${
                                activeTab === 'orders'
                                    ? 'text-ink font-semibold'
                                    : 'text-slate hover:text-ink'
                            }`}
                        >
                            <ShoppingBag className="w-3.5 h-3.5" />
                            <span>My Orders ({orders.length})</span>
                            {activeTab === 'orders' && (
                                <span
                                    className="absolute bottom-0 left-0 right-0 h-0.5 rounded-full"
                                    style={{ background: T.teal }}
                                />
                            )}
                        </button>

                        <button
                            onClick={() => {
                                setActiveTab('claims');
                                loadData(false);
                            }}
                            className={`pb-3 font-medium transition-colors relative flex items-center gap-2 ${
                                activeTab === 'claims'
                                    ? 'text-ink font-semibold'
                                    : 'text-slate hover:text-ink'
                            }`}
                        >
                            <FileText className="w-3.5 h-3.5" />
                            <span>My Claims ({claims.length})</span>
                            {activeTab === 'claims' && (
                                <span
                                    className="absolute bottom-0 left-0 right-0 h-0.5 rounded-full"
                                    style={{ background: T.teal }}
                                />
                            )}
                        </button>
                    </div>

                    <div className="flex items-center gap-2 mb-2">
                        <button
                            onClick={() => loadData(true)}
                            className="p-1.5 rounded text-slate hover:text-ink hover:bg-paper border border-slate-border transition-colors"
                            title="Refresh claims and orders"
                        >
                            <RefreshCw className="w-3.5 h-3.5" />
                        </button>

                        <button
                            onClick={() => {
                                const eligibleProducts = orders
                                    .flatMap(order => (order.items || []).map(item => ({
                                        orderId: order.order_number || order.id,
                                        productName: item.product_name,
                                        amount: item.unit_price_inr || order.total_inr || 0,
                                        sku: item.sku,
                                        itemId: item.id,
                                        canClaim: item.can_claim === true,
                                        eligibility: item.can_claim ? item.eligible_info : item.ineligible_reason
                                    })))
                                    .filter(item => item.orderId && item.productName);

                                setClaimModal({
                                    isOpen: true,
                                    orderId: null,
                                    productName: null,
                                    orderAmount: null,
                                    eligibleProducts,
                                    existingClaim: null
                                });
                            }}
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-white rounded-md hover:opacity-95 transition-opacity"
                            style={{ background: T.teal }}
                        >
                            <ShieldAlert className="w-3.5 h-3.5" />
                            New Support Claim
                        </button>
                    </div>
                </div>

                {/* Content Section */}
                {loading ? (
                    <div className="ledger-card p-12 flex flex-col items-center justify-center gap-3 text-slate">
                        <RefreshCw className="w-5 h-5 animate-spin" />
                        <span className="text-xs font-mono">Loading records from ledger...</span>
                    </div>
                ) : error ? (
                    <div className="ledger-card p-8 text-center space-y-3">
                        <AlertCircle className="w-6 h-6 text-claim-rust mx-auto" />
                        <p className="text-xs text-slate">{error}</p>
                        <button
                            onClick={loadData}
                            className="text-xs px-3 py-1.5 border border-slate-border rounded hover:bg-paper"
                        >
                            Retry
                        </button>
                    </div>
                ) : activeTab === 'orders' ? (
                    orders.length === 0 ? (
                        <div className="ledger-card p-12 text-center space-y-3">
                            <Package className="w-8 h-8 text-slate mx-auto stroke-1" />
                            <h3 className="font-serif text-base text-ink">No Orders Placed Yet</h3>
                            <p className="text-xs text-slate max-w-sm mx-auto">
                                You do not have any past orders on this account. Once an order is placed, it will be listed here with delivery dates and refund eligibility.
                            </p>
                        </div>
                    ) : (
                        <div className="space-y-4">
                            {orders.map((order) => (
                                <div key={order.id || order.order_number} className="ledger-card p-5 space-y-4">
                                    {/* Order Meta Bar */}
                                    <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-slate-border text-xs">
                                        <div className="flex items-center gap-3">
                                            <span className="font-mono font-semibold text-ink">
                                                {order.order_number || order.id}
                                            </span>
                                            <span className="text-slate">Placed: {formatDate(order.placed_at)}</span>
                                            {order.delivered_at && (
                                                <span className="text-slate">Delivered: {formatDate(order.delivered_at)}</span>
                                            )}
                                        </div>

                                        <div className="flex items-center gap-3">
                                            <span className="font-mono font-semibold text-ink">
                                                ₹{Number(order.total_inr || 0).toLocaleString('en-IN')}
                                            </span>
                                            <span
                                                className={`px-2 py-0.5 rounded text-[11px] font-medium uppercase tracking-wider ${
                                                    order.status === 'delivered'
                                                        ? 'badge-approved'
                                                        : 'badge-in-review'
                                                }`}
                                            >
                                                {order.status}
                                            </span>
                                        </div>
                                    </div>

                                    {/* Order Items */}
                                    <div className="divide-y divide-slate-border">
                                        {(order.items || []).map((item) => {
                                            const existingClaim = claims.find(c => {
                                                const cOrder = (c.order_id || '').toUpperCase();
                                                const curOrderNum = (order.order_number || order.id || '').toUpperCase();
                                                return cOrder && cOrder === curOrderNum;
                                            });

                                            return (
                                                <div
                                                    key={item.id || item.sku}
                                                    className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-4"
                                                >
                                                    <div className="flex items-start gap-3">
                                                        <div className="w-10 h-10 rounded border border-slate-border bg-paper flex items-center justify-center shrink-0">
                                                            <Package className="w-4 h-4 text-slate" />
                                                        </div>
                                                        <div>
                                                            <div className="text-xs font-medium text-ink">
                                                                {item.product_name}
                                                            </div>
                                                            <div className="flex items-center gap-2 mt-0.5 text-[11px] font-mono text-slate">
                                                                <span>SKU: {item.sku || 'N/A'}</span>
                                                                <span>•</span>
                                                                <span>Qty: {item.quantity || 1}</span>
                                                                <span>•</span>
                                                                <span>₹{Number(item.unit_price_inr || 0).toLocaleString('en-IN')}</span>
                                                            </div>

                                                            {/* Dynamic Eligibility & Claim Status Pill */}
                                                            <div className="mt-1.5 flex flex-wrap items-center gap-2">
                                                                {existingClaim ? (
                                                                    existingClaim.status === 'flagged' || existingClaim.status === 'in_review' ? (
                                                                        <span className="inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-300">
                                                                            <Clock className="w-3 h-3 text-amber-600" />
                                                                            Claim Status: PENDING SPECIALIST REVIEW
                                                                        </span>
                                                                    ) : existingClaim.status === 'auto_approved' || existingClaim.status === 'agent_approved' || existingClaim.status === 'approved' ? (
                                                                        <span className="inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded bg-emerald-50 text-emerald-800 border border-emerald-300">
                                                                            <CheckCircle2 className="w-3 h-3 text-emerald-600" />
                                                                            Claim Status: APPROVED (₹{Number(existingClaim.refund_amount || 0).toLocaleString('en-IN')})
                                                                        </span>
                                                                    ) : (
                                                                        <span className="inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded bg-red-50 text-red-800 border border-red-300">
                                                                            <AlertCircle className="w-3 h-3 text-red-600" />
                                                                            Claim Status: REJECTED
                                                                        </span>
                                                                    )
                                                                ) : (() => {
                                                                    const retStatus = getDynamicReturnStatus(order, item);
                                                                    return retStatus.canClaim ? (
                                                                        <span className="inline-flex items-center gap-1 text-[11px] text-verify-teal font-medium">
                                                                            <CheckCircle2 className="w-3 h-3" />
                                                                            {retStatus.label}
                                                                        </span>
                                                                    ) : (
                                                                        <span className="inline-flex items-center gap-1 text-[11px] text-claim-rust font-medium">
                                                                            <AlertCircle className="w-3 h-3" />
                                                                            {retStatus.label}
                                                                        </span>
                                                                    );
                                                                })()}
                                                            </div>
                                                        </div>
                                                    </div>

                                                    <div className="flex items-center gap-2 self-end sm:self-center">
                                                        {existingClaim ? (
                                                            <button
                                                                onClick={() => handleInitiateClaim(order, item, existingClaim)}
                                                                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded bg-amber-50 text-amber-900 border border-amber-300 hover:bg-amber-100 transition-colors shadow-sm"
                                                            >
                                                                <span>View Claim / Resume Chat</span>
                                                                <ArrowUpRight className="w-3.5 h-3.5" />
                                                            </button>
                                                        ) : getDynamicReturnStatus(order, item).canClaim ? (
                                                            <button
                                                                onClick={() => handleInitiateClaim(order, item)}
                                                                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded border border-slate-border hover:bg-paper transition-colors"
                                                                style={{ color: T.teal, borderColor: T.teal }}
                                                            >
                                                                <span>Report Issue / Claim</span>
                                                                <ArrowUpRight className="w-3.5 h-3.5" />
                                                            </button>
                                                        ) : (
                                                            <button
                                                                onClick={() => handleInitiateClaim(order, item)}
                                                                className="inline-flex items-center gap-1 px-2.5 py-1 text-xs text-slate border border-slate-border rounded hover:bg-paper"
                                                            >
                                                                <span>Inquire Policy</span>
                                                            </button>
                                                        )}
                                                    </div>
                                                </div>
                                            );
                                        })}
                                    </div>
                                </div>
                            ))}
                        </div>
                    )
                ) : (
                    /* Claims Tab */
                    claims.length === 0 ? (
                        <div className="ledger-card p-12 text-center space-y-3">
                            <FileText className="w-8 h-8 text-slate mx-auto stroke-1" />
                            <h3 className="font-serif text-base text-ink">No Claims Filed</h3>
                            <p className="text-xs text-slate max-w-sm mx-auto">
                                You do not have any open or resolved claims. If you received a defective or damaged product, click "New Support Claim" above.
                            </p>
                        </div>
                    ) : (
                        <div className="space-y-3">
                            {claims.map((claim) => (
                                <div key={claim.id} className="ledger-card p-5 space-y-3">
                                    <div className="flex flex-wrap items-center justify-between gap-3 text-xs">
                                        <div className="flex items-center gap-2">
                                            <span className="font-mono font-semibold text-ink">{claim.id}</span>
                                            <span className="text-slate font-medium">({claim.order_id || 'Order N/A'})</span>
                                            <span className="text-slate">•</span>
                                            <span className="text-slate">{formatDate(claim.created_at)}</span>
                                            {(claim.video_evidence || (claim.videos && claim.videos.length > 0)) && (
                                                <span className="inline-flex items-center gap-1 text-[10px] font-mono text-verify-teal bg-teal-50 px-1.5 py-0.5 rounded border border-teal-200">
                                                    📹 Video Evidence
                                                </span>
                                            )}
                                        </div>

                                        <span
                                            className={`px-2.5 py-0.5 rounded text-[11px] font-bold uppercase tracking-wider ${
                                                claim.status === 'auto_approved' || claim.status === 'agent_approved' || claim.status === 'approved'
                                                    ? 'bg-emerald-100 text-emerald-800 border border-emerald-300'
                                                    : claim.status === 'auto_rejected' || claim.status === 'agent_rejected' || claim.status === 'rejected'
                                                    ? 'bg-red-100 text-red-800 border border-red-300'
                                                    : 'bg-amber-100 text-amber-800 border border-amber-300'
                                            }`}
                                        >
                                            {claim.status === 'flagged' || claim.status === 'in_review'
                                                ? 'PENDING REVIEW'
                                                : claim.status === 'auto_approved' || claim.status === 'agent_approved' || claim.status === 'approved'
                                                ? 'APPROVED'
                                                : claim.status === 'auto_rejected' || claim.status === 'agent_rejected' || claim.status === 'rejected'
                                                ? 'REJECTED'
                                                : claim.status?.replace('_', ' ')}
                                        </span>
                                    </div>

                                    <div className="text-xs">
                                        <div className="font-medium text-ink">{claim.product_name}</div>
                                        <p className="text-slate mt-1 italic">"{claim.defect_description || 'No defect description provided.'}"</p>
                                    </div>

                                    <div className="pt-2 border-t border-slate-border flex flex-wrap items-center justify-between gap-3 text-xs">
                                        <div className="font-mono text-slate">
                                            Refund Amount: <span className="font-semibold text-ink">₹{Number(claim.refund_amount || 0).toLocaleString('en-IN')}</span>
                                            <span className="ml-3 text-[11px] text-slate">({claim.resolution || 'Awaiting specialist review'})</span>
                                        </div>
                                        
                                        <button
                                            onClick={() => {
                                                setClaimModal({
                                                    isOpen: true,
                                                    orderId: claim.order_id,
                                                    productName: claim.product_name,
                                                    orderAmount: claim.refund_amount,
                                                    existingClaim: claim
                                                });
                                            }}
                                            className="inline-flex items-center gap-1.5 px-3 py-1 text-xs font-semibold rounded bg-surface hover:bg-paper border border-slate-border text-ink hover:text-verify-teal transition-colors shadow-sm"
                                        >
                                            <span>View Chat / Track Progress</span>
                                            <ArrowUpRight className="w-3.5 h-3.5" />
                                        </button>
                                    </div>
                                </div>
                            ))}
                        </div>
                    )
                )}
            </main>

            {/* Separate Return & Claim Resolution Window */}
            <ReturnClaimModal
                isOpen={claimModal.isOpen}
                onClose={() => {
                    setClaimModal(prev => ({ ...prev, isOpen: false }));
                    loadData();
                }}
                orderId={claimModal.orderId}
                productName={claimModal.productName}
                orderAmount={claimModal.orderAmount}
                eligibleProducts={claimModal.eligibleProducts}
                existingClaim={claimModal.existingClaim}
                customerEmail={user?.email || profile?.email || 'customer1@example.com'}
                onClaimCreated={() => loadData()}
            />
        </div>
    );
};

export default CustomerOrders;
