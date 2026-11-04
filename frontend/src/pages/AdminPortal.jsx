import React, { useState, useEffect, useCallback } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../services/api';
import { Header } from '../components/common/Header';
import {
    BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer,
} from 'recharts';
import {
    LayoutDashboard, Users, Package, Shield, ClipboardList, Cpu,
    RefreshCw, ChevronRight, UserPlus, ToggleLeft, ToggleRight,
    Edit2, Save, X, PlusCircle, CheckCircle2, XCircle,
    TrendingUp, Clock, Zap, DollarSign, Trash2, Star
} from 'lucide-react';

const T = {
    teal: '#1F6F64',
    rust: '#A8491F',
    ink: '#1C2321',
    slate: '#5B6563',
    paper: '#F7F5F0',
    agentBlue: '#3A4F66',
};
const CHART_COLORS = [T.teal, T.rust, T.agentBlue, '#B8860B', '#6B4C9A', '#2E7D32'];
const NAV_ITEMS = [
    { id: 'analytics', label: 'Analytics',        Icon: LayoutDashboard },
    { id: 'agents',    label: 'Agent Management', Icon: Users },
    { id: 'policies',  label: 'Policy Editor',    Icon: Shield },
    { id: 'products',  label: 'Product Catalog',  Icon: Package },
    { id: 'audit',     label: 'Audit Log',        Icon: ClipboardList },
    { id: 'ai',        label: 'AI Quality',       Icon: Cpu },
    { id: 'ratings',   label: 'Agent Ratings',    Icon: Star },
];

const Spinner = () => <RefreshCw className="w-4 h-4 animate-spin" style={{ color: T.slate }} />;

function StatCard({ label, value, sub, Icon, accent }) {
    const color = accent || T.teal;
    return (
        <div className="ledger-card p-5 flex items-start gap-4">
            <div className="w-9 h-9 rounded flex items-center justify-center shrink-0"
                style={{ background: `${color}18`, border: `1px solid ${color}30` }}>
                <Icon className="w-4 h-4" style={{ color }} />
            </div>
            <div className="min-w-0">
                <div className="text-[11px] font-medium uppercase tracking-wider" style={{ color: T.slate }}>{label}</div>
                <div className="font-mono text-xl font-semibold mt-0.5" style={{ color: T.ink }}>{value}</div>
                {sub && <div className="text-[11px] mt-0.5" style={{ color: '#8A8578' }}>{sub}</div>}
            </div>
        </div>
    );
}

// ── Analytics ─────────────────────────────────────────────────────────────────
function Analytics() {
    const [data, setData] = useState(null);
    const [loading, setLoading] = useState(true);
    useEffect(() => {
        api.adminGetAnalytics().then(setData).catch(console.error).finally(() => setLoading(false));
    }, []);
    if (loading) return <div className="flex items-center justify-center h-64"><Spinner /></div>;
    if (!data) return <div className="text-sm p-6" style={{ color: T.slate }}>Failed to load analytics.</div>;
    const statusData = Object.entries(data.status_distribution || {}).map(([name, value]) => ({ name, value }));
    const defectData = Array.isArray(data.defect_distribution) ? data.defect_distribution : [];
    const defectTotal = defectData.reduce((sum, item) => sum + (Number(item.value) || 0), 0);
    return (
        <div className="space-y-6">
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
                <StatCard label="Total Claims" value={data.total_claims} Icon={TrendingUp} />
                <StatCard label="Auto-Resolution Rate" value={`${data.auto_resolution_rate_pct}%`} sub="Approved/rejected automatically" Icon={Zap} accent={T.teal} />
                <StatCard label="In Review Queue" value={data.in_review_queue_count} sub="Awaiting specialist" Icon={Clock} accent={T.rust} />
                <StatCard label="Refunds Approved" value={`₹${Number(data.total_refund_approved_inr || 0).toLocaleString('en-IN')}`} Icon={DollarSign} accent={T.agentBlue} />
            </div>
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                <div className="ledger-card p-5">
                    <div className="flex items-start justify-between gap-3 mb-5">
                        <h3 className="font-serif text-sm font-medium" style={{ color: T.ink }}>Defect Type Distribution</h3>
                        <span className="text-[10px] font-mono uppercase tracking-wide shrink-0" style={{ color: T.slate }}>
                            {defectTotal} total {defectTotal === 1 ? 'claim' : 'claims'}
                        </span>
                    </div>
                    {defectData.length > 0 && defectTotal > 0 ? (
                        <ul className="space-y-5" aria-label="Defect type distribution">
                            {defectData.map(({ name, value }, i) => {
                                const count = Number(value) || 0;
                                const share = (count / defectTotal) * 100;
                                return (
                                    <li key={name} className="space-y-2">
                                        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                                            <span className="min-w-0 break-words text-xs font-medium" style={{ color: T.ink }}>{name}</span>
                                            <span className="shrink-0 font-mono text-xs" style={{ color: T.slate }}>
                                                <strong style={{ color: T.ink }}>{count}</strong> {count === 1 ? 'claim' : 'claims'}
                                                <span className="ml-2">{Math.round(share)}%</span>
                                            </span>
                                        </div>
                                        <div
                                            className="h-2.5 w-full overflow-hidden rounded-full"
                                            style={{ background: `${T.slate}18` }}
                                            role="progressbar"
                                            aria-label={`${name} share`}
                                            aria-valuemin={0}
                                            aria-valuemax={100}
                                            aria-valuenow={Math.round(share)}
                                        >
                                            <div className="h-full rounded-full transition-[width]" style={{ width: `${share}%`, background: CHART_COLORS[i % CHART_COLORS.length] }} />
                                        </div>
                                    </li>
                                );
                            })}
                        </ul>
                    ) : (
                        <div className="flex min-h-[150px] items-center justify-center text-sm" style={{ color: T.slate }}>
                            No defect data available.
                        </div>
                    )}
                </div>
                <div className="ledger-card p-5">
                    <h3 className="font-serif text-sm font-medium mb-4" style={{ color: T.ink }}>Fraud Score Distribution</h3>
                    <ResponsiveContainer width="100%" height={220}>
                        <BarChart data={data.fraud_score_distribution} barSize={28}>
                            <XAxis dataKey="range" tick={{ fontSize: 10 }} />
                            <YAxis tick={{ fontSize: 10 }} />
                            <Tooltip />
                            <Bar dataKey="count" fill={T.teal} radius={[3, 3, 0, 0]} />
                        </BarChart>
                    </ResponsiveContainer>
                </div>
            </div>
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                <div className="ledger-card p-5">
                    <h3 className="font-serif text-sm font-medium mb-4" style={{ color: T.ink }}>Claim Status Breakdown</h3>
                    <div className="space-y-2">
                        {statusData.map(({ name, value }) => {
                            const pct = data.total_claims ? Math.round((value / data.total_claims) * 100) : 0;
                            return (
                                <div key={name} className="flex items-center gap-3">
                                    <span className="text-xs font-mono w-36 truncate capitalize" style={{ color: T.slate }}>{name.replace(/_/g, ' ')}</span>
                                    <div className="flex-1 bg-paper rounded-full h-1.5 overflow-hidden border border-slate-border">
                                        <div className="h-full rounded-full" style={{ width: `${pct}%`, background: T.teal }} />
                                    </div>
                                    <span className="text-xs font-mono w-8 text-right" style={{ color: T.ink }}>{value}</span>
                                </div>
                            );
                        })}
                    </div>
                </div>
                <div className="ledger-card p-5 space-y-3">
                    <h3 className="font-serif text-sm font-medium mb-2" style={{ color: T.ink }}>SLA Metrics (Sample Data)</h3>
                    <p className="text-xs" style={{ color: T.slate }}>Illustrative values. Live SLA measurement is not connected yet.</p>
                    {[
                        { label: 'Avg. Auto-Decision Latency', value: `${data.sla_metrics?.avg_auto_latency_seconds}s` },
                        { label: 'Avg. Agent Resolution Time', value: `${data.sla_metrics?.avg_agent_resolution_hours}h` },
                        { label: 'SLA Compliance Rate', value: `${data.sla_metrics?.sla_compliance_rate_pct}%` },
                    ].map(({ label, value }) => (
                        <div key={label} className="flex items-center justify-between py-2 border-b border-slate-border last:border-0">
                            <span className="text-xs" style={{ color: T.slate }}>{label}</span>
                            <span className="text-sm font-mono font-semibold" style={{ color: T.ink }}>{value}</span>
                        </div>
                    ))}
                </div>
            </div>
        </div>
    );
}

// ── Agent Management ──────────────────────────────────────────────────────────
function AgentManagement() {
    const [agents, setAgents] = useState([]);
    const [loading, setLoading] = useState(true);
    const [showInvite, setShowInvite] = useState(false);
    const [inviteForm, setInviteForm] = useState({ email: '', full_name: '', role: 'agent' });
    const [inviteResult, setInviteResult] = useState(null);
    const [inviting, setInviting] = useState(false);
    const [toggling, setToggling] = useState(null);
    const [deleting, setDeleting] = useState(null);
    const [updatingRole, setUpdatingRole] = useState(null);

    const fetchAgents = useCallback(async () => {
        setLoading(true);
        try { setAgents(await api.adminGetAgents()); } catch (e) { console.error(e); } finally { setLoading(false); }
    }, []);

    useEffect(() => { fetchAgents(); }, [fetchAgents]);

    const handleRoleChange = async (agent, newRole) => {
        if (updatingRole === agent.id) return;
        setUpdatingRole(agent.id);
        try {
            await api.adminUpdateAgentRole(agent.id, newRole);
            setAgents(prev => prev.map(a => a.id === agent.id ? { ...a, role: newRole } : a));
        } catch (e) {
            alert(`Failed to update role: ${e.message}`);
        } finally {
            setUpdatingRole(null);
        }
    };

    const handleToggle = async (agent) => {
        if (toggling) return;
        setToggling(agent.id);
        try {
            await api.adminToggleAgent(agent.id, !agent.is_active);
            setAgents(prev => prev.map(a => a.id === agent.id ? { ...a, is_active: !a.is_active } : a));
        } catch (e) { alert(`Failed: ${e.message}`); } finally { setToggling(null); }
    };
    const handleDelete = async (agent) => {
        if (!window.confirm(`Permanently remove staff member ${agent.full_name || agent.email} (${agent.role})?`)) return;
        setDeleting(agent.id);
        try {
            await api.adminDeleteAgent(agent.id);
            fetchAgents();
        } catch (e) {
            alert(`Failed to delete: ${e.message}`);
        } finally {
            setDeleting(null);
        }
    };
    const handleInvite = async (e) => {
        e.preventDefault();
        if (inviting) return;
        setInviting(true); setInviteResult(null);
        try {
            const res = await api.adminInviteAgent(inviteForm.email, inviteForm.full_name, inviteForm.role);
            setInviteResult({ type: 'ok', message: res.message || 'Staff role assigned.' });
            setInviteForm({ email: '', full_name: '', role: 'agent' });
            await fetchAgents();
        } catch (e) { setInviteResult({ type: 'err', message: e.message }); } finally { setInviting(false); }
    };
    return (
        <div className="space-y-5">
            <div className="flex items-center justify-between">
                <h2 className="font-serif text-base font-medium" style={{ color: T.ink }}>Staff & Agents Directory</h2>
                <button onClick={() => setShowInvite(v => !v)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 text-white text-xs font-medium rounded-md hover:opacity-90 transition-opacity"
                    style={{ background: T.teal }}>
                    <UserPlus className="w-3.5 h-3.5" /> Add Staff Member
                </button>
            </div>
            {showInvite && (
                <div className="ledger-card p-5 space-y-4" style={{ borderLeft: `2px solid ${T.teal}` }}>
                    <div className="flex items-center justify-between">
                        <div>
                            <h3 className="text-sm font-medium" style={{ color: T.ink }}>Add or Convert Staff Member</h3>
                            <p className="text-[11px] text-slate mt-0.5">Enter any email and choose role — upgrades customer account or registers new staff immediately.</p>
                        </div>
                        <button onClick={() => { setShowInvite(false); setInviteResult(null); }}><X className="w-4 h-4" style={{ color: T.slate }} /></button>
                    </div>
                    <form onSubmit={handleInvite} className="grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
                        <div className="sm:col-span-2">
                            <label className="block text-[11px] mb-1 font-medium" style={{ color: T.slate }}>Email Address</label>
                            <input 
                                required 
                                type="email" 
                                value={inviteForm.email}
                                onChange={e => setInviteForm(p => ({ ...p, email: e.target.value }))}
                                placeholder="e.g. sam@gmail.com or admin@company.com"
                                className="w-full bg-paper border border-slate-border rounded px-3 py-2 text-xs focus:outline-none"
                                style={{ color: T.ink }} 
                            />
                        </div>
                        <div>
                            <label className="block text-[11px] mb-1 font-medium" style={{ color: T.slate }}>Assigned Role</label>
                            <select
                                value={inviteForm.role}
                                onChange={e => setInviteForm(p => ({ ...p, role: e.target.value }))}
                                className="w-full bg-paper border border-slate-border rounded px-3 py-2 text-xs focus:outline-none"
                                style={{ color: T.ink }}
                            >
                                <option value="agent">Support Specialist (Agent)</option>
                                <option value="admin">Platform Administrator (Admin)</option>
                            </select>
                        </div>
                        <div>
                            <button 
                                type="submit" 
                                disabled={inviting || !inviteForm.email}
                                className="w-full px-4 py-2 text-white text-xs font-medium rounded-md disabled:opacity-50 hover:opacity-90 transition-opacity"
                                style={{ background: T.teal }}>
                                {inviting ? 'Saving...' : 'Add / Convert Staff'}
                            </button>
                        </div>
                        {inviteResult && (
                            <div className="sm:col-span-4">
                                <span className="text-xs font-medium" style={{ color: inviteResult.type === 'ok' ? T.teal : T.rust }}>
                                    {inviteResult.message}
                                </span>
                            </div>
                        )}
                    </form>
                </div>
            )}
            <div className="ledger-card overflow-hidden">
                {loading ? <div className="flex items-center justify-center h-32"><Spinner /></div> : (
                    <table className="w-full text-xs">
                        <thead>
                            <tr className="bg-paper border-b border-slate-border">
                                {['Name', 'Email', 'Role', 'Status', 'Actions'].map(h => (
                                    <th key={h} className="text-left text-[11px] font-medium uppercase tracking-wider px-4 py-3" style={{ color: T.slate }}>{h}</th>
                                ))}
                            </tr>
                        </thead>
                        <tbody>
                            {agents.length === 0 ? (
                                <tr><td colSpan={5} className="text-center py-12 text-xs" style={{ color: T.slate }}>No agents found.</td></tr>
                            ) : agents.map(agent => (
                                <tr key={agent.id} className="border-b border-slate-border last:border-0 hover:bg-paper/50 transition-colors">
                                    <td className="px-4 py-3 font-medium" style={{ color: T.ink }}>{agent.full_name || '—'}</td>
                                    <td className="px-4 py-3 font-mono" style={{ color: T.slate }}>{agent.email}</td>
                                    <td className="px-4 py-3">
                                        <select
                                            value={agent.role}
                                            disabled={updatingRole === agent.id}
                                            onChange={e => handleRoleChange(agent, e.target.value)}
                                            className={`px-2 py-1 rounded text-[11px] font-medium uppercase font-mono border focus:outline-none cursor-pointer transition-colors ${
                                                agent.role === 'admin' 
                                                    ? 'bg-amber-100 text-amber-800 border-amber-300 hover:bg-amber-200' 
                                                    : 'bg-blue-50 text-agent-blue border-blue-200 hover:bg-blue-100'
                                            }`}
                                            title="Click to switch role (Agent or Admin)"
                                        >
                                            <option value="agent">AGENT (Support)</option>
                                            <option value="admin">ADMIN (Platform)</option>
                                        </select>
                                    </td>
                                    <td className="px-4 py-3">
                                        <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-medium ${agent.is_active ? 'badge-approved' : 'badge-rejected'}`}>
                                            {agent.is_active ? <CheckCircle2 className="w-3 h-3" /> : <XCircle className="w-3 h-3" />}
                                            {agent.is_active ? 'Active' : 'Inactive'}
                                        </span>
                                    </td>
                                    <td className="px-4 py-3">
                                        <div className="flex items-center gap-2">
                                            <button onClick={() => handleToggle(agent)} disabled={toggling === agent.id}
                                                className="inline-flex items-center gap-1.5 text-[11px] font-medium px-2.5 py-1 rounded border border-slate-border hover:bg-paper transition-colors disabled:opacity-40">
                                                {toggling === agent.id ? <Spinner /> : (
                                                    agent.is_active
                                                        ? <><ToggleLeft className="w-3.5 h-3.5" style={{ color: T.rust }} /> Deactivate</>
                                                        : <><ToggleRight className="w-3.5 h-3.5" style={{ color: T.teal }} /> Reactivate</>
                                                )}
                                            </button>
                                            <button 
                                                onClick={() => handleDelete(agent)} 
                                                disabled={deleting === agent.id}
                                                className="p-1 rounded text-slate hover:text-claim-rust hover:bg-claim-rust/10 transition-colors disabled:opacity-40"
                                                title="Delete staff account"
                                            >
                                                {deleting === agent.id ? <Spinner /> : <Trash2 className="w-3.5 h-3.5 text-claim-rust" />}
                                            </button>
                                        </div>
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                )}
            </div>
        </div>
    );
}

// ── Policy Editor ─────────────────────────────────────────────────────────────
const POLICY_META = {
    max_refund_days:                    { label: 'Return Window',                     unit: 'days',   type: 'number', hint: 'Maximum days after purchase for a valid return claim.' },
    max_refund_amount:                  { label: 'Refund Ceiling',                    unit: '₹',      type: 'number', hint: 'Maximum refund amount in INR per claim.' },
    low_value_auto_refund_threshold:    { label: 'Instant Auto-Refund Ceiling',       unit: '₹',      type: 'number', hint: 'Orders at or below this amount are auto-approved instantly if claim history is clean.' },
    max_allowed_claims_for_auto_refund: { label: 'Max Past Claims for Instant Refund', unit: 'claims', type: 'number', hint: 'Maximum prior claims allowed for a customer to qualify for instant low-value refund.' },
    requires_photo_threshold_inr:       { label: 'Photo Required Above',              unit: '₹',      type: 'number', hint: 'Claims above this amount must include photographic evidence.' },
    auto_approval_max_fraud_score:      { label: 'Auto-Approve Max Fraud Score',      unit: '/100',  type: 'number', hint: 'Claims at or below this fraud score are auto-approved.' },
    auto_reject_min_fraud_score:        { label: 'Auto-Reject Min Fraud Score',        unit: '/100',  type: 'number', hint: 'Claims at or above this fraud score are auto-rejected.' },
    repeat_claim_abuse_limit:           { label: 'Abuse Claim Limit',                 unit: 'claims', type: 'number', hint: 'Prior claims before flagging as repeat abuser.' },
    eligible_defects:                   { label: 'Eligible Defect Keywords',          unit: '',       type: 'text',   hint: 'Comma-separated keywords that qualify for a refund.' },
};
function PolicyEditor() {
    const [policies, setPolicies] = useState({});
    const [loading, setLoading] = useState(true);
    const [editing, setEditing] = useState(null);
    const [editVal, setEditVal] = useState('');
    const [saving, setSaving] = useState(false);
    const [saveMsg, setSaveMsg] = useState(null);
    useEffect(() => {
        api.adminGetPolicies().then(setPolicies).catch(console.error).finally(() => setLoading(false));
    }, []);
    const handleSave = async (key) => {
        setSaving(true); setSaveMsg(null);
        try {
            const value = POLICY_META[key]?.type === 'number' ? Number(editVal) : editVal;
            await api.adminUpdatePolicy(key, value);
            setPolicies(prev => ({ ...prev, [key]: value }));
            setEditing(null);
            setSaveMsg({ key, type: 'ok' });
            setTimeout(() => setSaveMsg(null), 2500);
        } catch (e) { setSaveMsg({ key, type: 'err', msg: e.message }); } finally { setSaving(false); }
    };
    return (
        <div className="space-y-5">
            <div className="flex items-center justify-between">
                <h2 className="font-serif text-base font-medium" style={{ color: T.ink }}>Policy Thresholds</h2>
                <span className="text-[11px] font-mono" style={{ color: '#8A8578' }}>All changes audit-logged automatically</span>
            </div>
            {loading ? <div className="flex items-center justify-center h-32"><Spinner /></div> : (
                <div className="ledger-card divide-y divide-slate-border">
                    {Object.entries(POLICY_META).map(([key, meta]) => {
                        const current = policies[key];
                        const isEditing = editing === key;
                        const saved = saveMsg?.key === key;
                        return (
                            <div key={key} className="p-4 flex items-start gap-4 hover:bg-paper/40 transition-colors group">
                                <div className="flex-1 min-w-0">
                                    <div className="text-sm font-medium" style={{ color: T.ink }}>{meta.label}</div>
                                    <div className="text-[11px] mt-0.5" style={{ color: '#8A8578' }}>{meta.hint}</div>
                                    {isEditing ? (
                                        <div className="flex items-center gap-2 mt-2">
                                            <input type={meta.type === 'text' ? 'text' : 'number'}
                                                className="bg-paper border rounded px-3 py-1.5 text-xs font-mono focus:outline-none"
                                                style={{ borderColor: T.teal, color: T.ink, width: meta.type === 'text' ? '100%' : '8rem' }}
                                                value={editVal} onChange={e => setEditVal(e.target.value)} autoFocus />
                                            <button onClick={() => handleSave(key)} disabled={saving}
                                                className="px-3 py-1.5 text-white text-xs rounded-md font-medium disabled:opacity-50 flex items-center gap-1"
                                                style={{ background: T.teal }}>
                                                <Save className="w-3 h-3" />{saving ? 'Saving...' : 'Save'}
                                            </button>
                                            <button onClick={() => setEditing(null)} className="px-3 py-1.5 text-xs border border-slate-border rounded-md hover:bg-paper">Cancel</button>
                                        </div>
                                    ) : (
                                        <div className="flex items-center gap-2 mt-1.5">
                                            <span className="font-mono text-sm font-semibold" style={{ color: T.ink }}>
                                                {meta.unit === '₹' ? `₹${Number(current).toLocaleString('en-IN')}` : `${current}${meta.unit ? ' ' + meta.unit : ''}`}
                                            </span>
                                            {saved && saveMsg?.type === 'ok' && (
                                                <span className="text-[11px] flex items-center gap-1" style={{ color: T.teal }}><CheckCircle2 className="w-3 h-3" /> Saved</span>
                                            )}
                                        </div>
                                    )}
                                </div>
                                {!isEditing && (
                                    <button onClick={() => { setEditing(key); setEditVal(String(current ?? '')); }}
                                        className="opacity-0 group-hover:opacity-100 transition-opacity p-1.5 border border-slate-border rounded" style={{ color: T.slate }}>
                                        <Edit2 className="w-3.5 h-3.5" />
                                    </button>
                                )}
                            </div>
                        );
                    })}
                </div>
            )}
        </div>
    );
}

// ── Product Catalog ───────────────────────────────────────────────────────────
function ProductCatalog() {
    const [products, setProducts] = useState([]);
    const [loading, setLoading] = useState(true);
    const [showForm, setShowForm] = useState(false);
    const [form, setForm] = useState({ sku: '', name: '', brand: '', category: '', description: '', price_inr: '' });
    const [creating, setCreating] = useState(false);
    const [createMsg, setCreateMsg] = useState(null);
    const fetchProducts = useCallback(async () => {
        setLoading(true);
        try { setProducts(await api.adminGetProducts()); } catch (e) { console.error(e); } finally { setLoading(false); }
    }, []);
    useEffect(() => { fetchProducts(); }, [fetchProducts]);
    const handleCreate = async (e) => {
        e.preventDefault(); setCreating(true); setCreateMsg(null);
        try {
            await api.adminCreateProduct({ ...form, price_inr: Number(form.price_inr) });
            setCreateMsg({ type: 'ok', msg: `Product "${form.name}" created.` });
            setForm({ sku: '', name: '', brand: '', category: '', description: '', price_inr: '' });
            setShowForm(false); fetchProducts();
        } catch (e) { setCreateMsg({ type: 'err', msg: e.message }); } finally { setCreating(false); }
    };
    return (
        <div className="space-y-5">
            <div className="flex items-center justify-between">
                <h2 className="font-serif text-base font-medium" style={{ color: T.ink }}>Product Catalog ({products.length})</h2>
                <button onClick={() => setShowForm(v => !v)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 text-white text-xs font-medium rounded-md hover:opacity-90 transition-opacity"
                    style={{ background: T.teal }}>
                    <PlusCircle className="w-3.5 h-3.5" /> Add Product
                </button>
            </div>
            {createMsg && (
                <div className={`text-xs px-4 py-2 rounded-md border ${createMsg.type === 'ok' ? 'badge-approved' : 'badge-rejected'}`}>{createMsg.msg}</div>
            )}
            {showForm && (
                <div className="ledger-card p-5" style={{ borderLeft: `2px solid ${T.teal}` }}>
                    <h3 className="text-sm font-medium mb-4" style={{ color: T.ink }}>New Product Entry</h3>
                    <form onSubmit={handleCreate} className="grid grid-cols-2 gap-3">
                        {[
                            { key: 'sku', label: 'SKU', placeholder: 'PROD-001' },
                            { key: 'name', label: 'Product Name', placeholder: 'Samsung Galaxy S24' },
                            { key: 'brand', label: 'Brand', placeholder: 'Samsung' },
                            { key: 'category', label: 'Category', placeholder: 'Smartphones' },
                            { key: 'price_inr', label: 'Price (₹)', placeholder: '79999', type: 'number' },
                        ].map(({ key, label, placeholder, type = 'text' }) => (
                            <div key={key}>
                                <label className="block text-[11px] mb-1" style={{ color: T.slate }}>{label}</label>
                                <input required type={type} value={form[key]}
                                    onChange={e => setForm(p => ({ ...p, [key]: e.target.value }))}
                                    placeholder={placeholder}
                                    className="w-full bg-paper border border-slate-border rounded px-3 py-2 text-xs focus:outline-none"
                                    style={{ color: T.ink }} />
                            </div>
                        ))}
                        <div className="col-span-2">
                            <label className="block text-[11px] mb-1" style={{ color: T.slate }}>Description</label>
                            <textarea required rows={2} value={form.description}
                                onChange={e => setForm(p => ({ ...p, description: e.target.value }))}
                                placeholder="Brief product description..."
                                className="w-full bg-paper border border-slate-border rounded px-3 py-2 text-xs focus:outline-none resize-none"
                                style={{ color: T.ink }} />
                        </div>
                        <div className="col-span-2 flex gap-3">
                            <button type="submit" disabled={creating}
                                className="px-4 py-2 text-white text-xs font-medium rounded-md disabled:opacity-50"
                                style={{ background: T.teal }}>{creating ? 'Creating...' : 'Create Product'}</button>
                            <button type="button" onClick={() => setShowForm(false)}
                                className="px-4 py-2 border border-slate-border text-xs rounded-md hover:bg-paper">Cancel</button>
                        </div>
                    </form>
                </div>
            )}
            {loading ? <div className="flex items-center justify-center h-32"><Spinner /></div> : (
                <div className="ledger-card overflow-hidden">
                    <table className="w-full text-xs">
                        <thead>
                            <tr className="bg-paper border-b border-slate-border">
                                {['SKU', 'Name', 'Brand', 'Category', 'Price (₹)'].map(h => (
                                    <th key={h} className="text-left text-[11px] font-medium uppercase tracking-wider px-4 py-3" style={{ color: T.slate }}>{h}</th>
                                ))}
                            </tr>
                        </thead>
                        <tbody>
                            {products.length === 0 ? (
                                <tr><td colSpan={5} className="text-center py-12 text-xs" style={{ color: T.slate }}>No products found.</td></tr>
                            ) : products.slice(0, 50).map(p => (
                                <tr key={p.sku || p.id} className="border-b border-slate-border last:border-0 hover:bg-paper/50 transition-colors">
                                    <td className="px-4 py-3 font-mono" style={{ color: T.slate }}>{p.sku}</td>
                                    <td className="px-4 py-3 font-medium" style={{ color: T.ink }}>{p.name}</td>
                                    <td className="px-4 py-3" style={{ color: T.slate }}>{p.brand}</td>
                                    <td className="px-4 py-3" style={{ color: T.slate }}>{p.category}</td>
                                    <td className="px-4 py-3 font-mono font-semibold" style={{ color: T.ink }}>₹{Number(p.price_inr || 0).toLocaleString('en-IN')}</td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            )}
        </div>
    );
}

// ── Audit Log ─────────────────────────────────────────────────────────────────
const ACTION_COLORS = {
    CLAIM_APPROVE: '#1F6F64', CLAIM_REJECT: '#A8491F', UPDATE_POLICY: '#B8860B',
    INVITE_AGENT: '#3A4F66', CREATE_AGENT_WITH_PASSWORD: '#3A4F66',
    DEACTIVATE_AGENT: '#A8491F', REACTIVATE_AGENT: '#1F6F64', CREATE_PRODUCT: '#1F6F64',
};
function AuditLog() {
    const [logs, setLogs] = useState([]);
    const [loading, setLoading] = useState(true);
    const [search, setSearch] = useState('');
    useEffect(() => {
        api.adminGetAuditLogs().then(setLogs).catch(console.error).finally(() => setLoading(false));
    }, []);
    const filtered = logs.filter(l => {
        const q = search.toLowerCase();
        return !q || (l.action || '').toLowerCase().includes(q) || (l.actor_role || '').toLowerCase().includes(q) || (l.entity_id || '').toLowerCase().includes(q);
    });
    return (
        <div className="space-y-5">
            <div className="flex items-center justify-between">
                <h2 className="font-serif text-base font-medium" style={{ color: T.ink }}>Audit Trail</h2>
                <input value={search} onChange={e => setSearch(e.target.value)}
                    placeholder="Filter by action, role, entity..."
                    className="w-56 bg-paper border border-slate-border rounded px-3 py-1.5 text-xs focus:outline-none"
                    style={{ color: T.ink }} />
            </div>
            {loading ? <div className="flex items-center justify-center h-32"><Spinner /></div> : (
                <div className="ledger-card divide-y divide-slate-border">
                    {filtered.length === 0 ? (
                        <div className="text-center py-12 text-xs" style={{ color: T.slate }}>No audit entries found.</div>
                    ) : filtered.map((log, i) => {
                        const color = ACTION_COLORS[log.action] || T.slate;
                        return (
                            <div key={log.id || i} className="p-4 flex items-start gap-4 hover:bg-paper/40 transition-colors">
                                <div className="w-2 h-2 rounded-full mt-1.5 shrink-0" style={{ background: color }} />
                                <div className="flex-1 min-w-0">
                                    <div className="flex items-center gap-2 flex-wrap">
                                        <span className="text-xs font-mono font-semibold" style={{ color }}>{log.action}</span>
                                        <span className="text-[11px]" style={{ color: T.slate }}>on</span>
                                        <span className="text-xs font-mono truncate max-w-xs" style={{ color: T.ink }}>{log.entity_id}</span>
                                    </div>
                                    <div className="flex items-center gap-3 mt-1">
                                        <span className="text-[11px]" style={{ color: T.slate }}>by</span>
                                        <span className="text-[11px] font-medium capitalize" style={{ color: log.actor_role === 'admin' ? T.rust : T.agentBlue }}>{log.actor_role}</span>
                                        <span className="text-[11px] font-mono" style={{ color: T.slate }}>{(log.actor_id || '').slice(0, 12)}…</span>
                                    </div>
                                </div>
                                <span className="text-[10px] font-mono shrink-0" style={{ color: T.slate }}>
                                    {log.created_at ? new Date(log.created_at).toLocaleString() : '—'}
                                </span>
                            </div>
                        );
                    })}
                </div>
            )}
        </div>
    );
}

// ── AI Quality ────────────────────────────────────────────────────────────────
const MODEL_LABEL = {
    'meta/llama-3.2-11b-vision-instruct': 'Llama 3.2 Vision (11B)',
    'fail_closed_fallback': 'Fail-Closed Safety Engine',
};
function AIQuality() {
    const [logs, setLogs] = useState([]);
    const [loading, setLoading] = useState(true);
    useEffect(() => {
        api.adminGetAILogs().then(setLogs).catch(console.error).finally(() => setLoading(false));
    }, []);
    const modelStats = {};
    logs.forEach(l => {
        const key = MODEL_LABEL[l.model_name] || l.model_name || 'Unknown';
        if (!modelStats[key]) modelStats[key] = { calls: 0, success: 0, total_ms: 0 };
        modelStats[key].calls++;
        if (l.parse_success) modelStats[key].success++;
        modelStats[key].total_ms += l.latency_ms || 0;
    });
    return (
        <div className="space-y-5">
            <h2 className="font-serif text-base font-medium" style={{ color: T.ink }}>AI Model Telemetry</h2>
            {Object.keys(modelStats).length > 0 && (
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                    {Object.entries(modelStats).map(([model, stats]) => {
                        const parseRate = stats.calls > 0 ? Math.round((stats.success / stats.calls) * 100) : 0;
                        const avgMs = stats.calls > 0 ? Math.round(stats.total_ms / stats.calls) : 0;
                        return (
                            <div key={model} className="ledger-card p-5 space-y-3">
                                <div className="font-mono text-xs font-semibold" style={{ color: T.ink }}>{model}</div>
                                <div className="grid grid-cols-3 gap-3">
                                    {[{ label: 'Total Calls', value: stats.calls }, { label: 'Parse Success', value: `${parseRate}%` }, { label: 'Avg Latency', value: `${avgMs}ms` }].map(({ label, value }) => (
                                        <div key={label} className="text-center">
                                            <div className="font-mono text-lg font-semibold" style={{ color: T.ink }}>{value}</div>
                                            <div className="text-[11px]" style={{ color: T.slate }}>{label}</div>
                                        </div>
                                    ))}
                                </div>
                                <div className="w-full h-1.5 rounded-full overflow-hidden border border-slate-border" style={{ background: T.paper }}>
                                    <div className="h-full rounded-full" style={{ width: `${parseRate}%`, background: parseRate > 80 ? T.teal : T.rust }} />
                                </div>
                            </div>
                        );
                    })}
                </div>
            )}
            {loading ? <div className="flex items-center justify-center h-32"><Spinner /></div> : (
                <div className="ledger-card overflow-hidden">
                    <table className="w-full text-xs">
                        <thead>
                            <tr className="bg-paper border-b border-slate-border">
                                {['Timestamp', 'Model', 'Call Type', 'Latency', 'Tokens', 'Parse OK'].map(h => (
                                    <th key={h} className="text-left text-[11px] font-medium uppercase tracking-wider px-4 py-3" style={{ color: T.slate }}>{h}</th>
                                ))}
                            </tr>
                        </thead>
                        <tbody>
                            {logs.length === 0 ? (
                                <tr><td colSpan={6} className="text-center py-12 text-xs" style={{ color: T.slate }}>No AI call logs recorded yet.</td></tr>
                            ) : logs.slice(0, 100).map((log, i) => (
                                <tr key={log.id || i} className="border-b border-slate-border last:border-0 hover:bg-paper/50 transition-colors">
                                    <td className="px-4 py-3 font-mono" style={{ color: '#8A8578' }}>{log.created_at ? new Date(log.created_at).toLocaleString() : '—'}</td>
                                    <td className="px-4 py-3 font-mono text-[11px] max-w-xs truncate" style={{ color: T.ink }}>{MODEL_LABEL[log.model_name] || log.model_name || '—'}</td>
                                    <td className="px-4 py-3" style={{ color: T.slate }}>{log.call_type || '—'}</td>
                                    <td className="px-4 py-3 font-mono">{log.latency_ms != null ? `${log.latency_ms}ms` : '—'}</td>
                                    <td className="px-4 py-3 font-mono">{log.total_tokens || '—'}</td>
                                    <td className="px-4 py-3">
                                        {log.parse_success
                                            ? <span className="badge-approved px-2 py-0.5 rounded text-[10px] font-medium">YES</span>
                                            : <span className="badge-rejected px-2 py-0.5 rounded text-[10px] font-medium">NO</span>}
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            )}
        </div>
    );
}

// ── Agent Ratings ─────────────────────────────────────────────────────────────
function StarDisplay({ value }) {
    const safeVal = (typeof value === 'number' && !isNaN(value)) ? value : 0;
    const rounded = Math.round(safeVal * 2) / 2;
    return (
        <div className="flex items-center gap-0.5">
            {[1, 2, 3, 4, 5].map(s => (
                <Star
                    key={s}
                    className="w-3.5 h-3.5"
                    fill={rounded >= s ? '#F59E0B' : (rounded >= s - 0.5 ? '#F59E0B' : 'none')}
                    stroke="#F59E0B"
                    opacity={rounded >= s - 0.5 ? 1 : 0.25}
                />
            ))}
            <span className="ml-1.5 text-xs font-mono font-semibold" style={{ color: '#1C2321' }}>{safeVal.toFixed(1)}</span>
        </div>
    );
}

function AgentRatings() {
    const [data, setData] = useState(null);
    const [loading, setLoading] = useState(true);
    const [err, setErr] = useState(null);
    useEffect(() => {
        api.adminGetAgentRatings()
            .then(res => setData(res))
            .catch(e => { setErr(e.message); setData({ raw_ratings: [], by_agent: [] }); })
            .finally(() => setLoading(false));
    }, []);

    if (loading) return <div className="flex items-center justify-center h-64"><Spinner /></div>;

    const byAgent = data?.by_agent || [];
    const rawRatings = data?.raw_ratings || [];
    const hasData = rawRatings.length > 0;
    const overallAvg = hasData ? rawRatings.reduce((s, r) => s + (Number(r.rating) || 0), 0) / rawRatings.length : 0;

    return (
        <div className="space-y-6">
            <div className="flex items-center justify-between">
                <h2 className="font-serif text-base font-medium" style={{ color: T.ink }}>Agent Performance Ratings</h2>
                {err && <span className="text-[11px] px-2 py-0.5 rounded bg-red-50 border border-red-200 text-red-700">{err}</span>}
            </div>

            {!hasData ? (
                <div className="ledger-card p-14 flex flex-col items-center gap-4 text-center">
                    <div className="w-14 h-14 rounded-full flex items-center justify-center" style={{ background: `${T.teal}15` }}>
                        <Star className="w-7 h-7" style={{ color: T.teal }} />
                    </div>
                    <div>
                        <div className="font-serif text-sm font-medium mb-1" style={{ color: T.ink }}>No Ratings Yet</div>
                        <div className="text-xs max-w-sm" style={{ color: T.slate }}>
                            Ratings appear here once customers submit feedback after a live agent resolves their claim. The star widget (1–5) shows automatically in the customer chat.
                        </div>
                    </div>
                </div>
            ) : (
                <>
                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                        <StatCard label="Overall Avg Rating" value={`${overallAvg.toFixed(1)} / 5`} Icon={Star} accent="#F59E0B" />
                        <StatCard label="Total Reviews" value={rawRatings.length} Icon={Users} accent={T.teal} />
                        <StatCard label="Agents Rated" value={byAgent.length} Icon={TrendingUp} accent={T.agentBlue} />
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                        {byAgent.map(ag => {
                            const agAvg = typeof ag.avg_rating === 'number' ? ag.avg_rating : 0;
                            return (
                                <div key={ag.agent_id} className="ledger-card p-5 space-y-3">
                                    <div className="flex items-center gap-3">
                                        <div className="w-9 h-9 rounded-full flex items-center justify-center text-white text-sm font-bold" style={{ background: T.agentBlue }}>
                                            {(ag.agent_id || '??').slice(-2).toUpperCase()}
                                        </div>
                                        <div>
                                            <div className="text-xs font-medium" style={{ color: T.ink }}>{ag.agent_id || '—'}</div>
                                            <div className="text-[11px]" style={{ color: T.slate }}>{ag.total_ratings} rating{ag.total_ratings !== 1 ? 's' : ''}</div>
                                        </div>
                                    </div>
                                    <StarDisplay value={agAvg} />
                                </div>
                            );
                        })}
                    </div>

                    <div className="ledger-card overflow-hidden">
                        <div className="px-5 py-3 border-b border-slate-border">
                            <h3 className="text-sm font-medium" style={{ color: T.ink }}>All Customer Ratings</h3>
                        </div>
                        <table className="w-full text-xs">
                            <thead>
                                <tr className="bg-paper border-b border-slate-border">
                                    {['Agent', 'Stars', 'Comment', 'Date'].map(h => (
                                        <th key={h} className="text-left text-[11px] font-medium uppercase tracking-wider px-4 py-3" style={{ color: T.slate }}>{h}</th>
                                    ))}
                                </tr>
                            </thead>
                            <tbody>
                                {rawRatings.map((r, i) => (
                                    <tr key={r.id || i} className="border-b border-slate-border last:border-0 hover:bg-paper/50 transition-colors">
                                        <td className="px-4 py-3 font-mono text-[11px]" style={{ color: T.agentBlue }}>{r.agent_id || '—'}</td>
                                        <td className="px-4 py-3">
                                            <div className="flex items-center gap-0.5">
                                                {[1,2,3,4,5].map(s => (
                                                    <Star key={s} className="w-3 h-3" fill={(Number(r.rating)||0) >= s ? '#F59E0B' : 'none'} stroke="#F59E0B" opacity={(Number(r.rating)||0) >= s ? 1 : 0.25} />
                                                ))}
                                            </div>
                                        </td>
                                        <td className="px-4 py-3" style={{ color: T.slate }}>{r.comment || <span className="italic opacity-50">No comment</span>}</td>
                                        <td className="px-4 py-3 font-mono" style={{ color: '#8A8578' }}>{r.created_at ? new Date(r.created_at).toLocaleDateString('en-IN') : '—'}</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </>
            )}
        </div>
    );
}

// ── Root AdminPortal ──────────────────────────────────────────────────────────
export const AdminPortal = () => {
    const [searchParams] = useSearchParams();
    const sectionParam = searchParams.get('section');
    const VALID_SECTIONS = ['analytics', 'agents', 'policies', 'products', 'audit', 'ai', 'ratings'];
    const activeSection = VALID_SECTIONS.includes(sectionParam) ? sectionParam : 'analytics';
    const SECTIONS = {
        analytics: <Analytics />,
        agents:    <AgentManagement />,
        policies:  <PolicyEditor />,
        products:  <ProductCatalog />,
        audit:     <AuditLog />,
        ai:        <AIQuality />,
        ratings:   <AgentRatings />,
    };
    return (
        <div className="flex flex-col min-h-screen bg-paper text-ink">
            <Header />
            <main className="flex-1 overflow-y-auto">
                <div className="max-w-6xl mx-auto p-6 sm:p-8">
                    {SECTIONS[activeSection]}
                </div>
            </main>
        </div>
    );
};

