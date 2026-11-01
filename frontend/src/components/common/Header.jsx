import React, { useState } from 'react';
import { Link, useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { api } from '../../services/api';
import { 
    FileCheck2, Bell, LogOut, ChevronDown, CheckCircle2, Trash2
} from 'lucide-react';

export const Header = () => {
    const { user, profile, role, logout } = useAuth();
    const navigate = useNavigate();
    const location = useLocation();
    const [dropdownOpen, setDropdownOpen] = useState(false);
    const [notificationsOpen, setNotificationsOpen] = useState(false);
    const [isClearingHistory, setIsClearingHistory] = useState(false);

    const handleLogout = async () => {
        await logout();
        navigate('/login');
    };

    const handleClearClaimHistory = async () => {
        const confirmed = window.confirm(
            'Permanently clear all claim history, evidence records, and chat sessions? Orders will be preserved. This cannot be undone.'
        );
        if (!confirmed || isClearingHistory) return;

        setIsClearingHistory(true);
        try {
            await api.resetClaimsQueue();
            setDropdownOpen(false);
            window.alert('Claim history and chat sessions cleared. Orders were preserved.');
        } catch (error) {
            window.alert(error.message || 'Could not clear claim history.');
        } finally {
            setIsClearingHistory(false);
        }
    };

    const isActive = (path) => location.pathname === path;

    // Role-differentiated theme accents
    const roleConfig = {
        customer: {
            brandTag: 'Customer Ledger',
            brandBadge: 'bg-emerald-50 text-emerald-800 border-emerald-200/80',
            activePill: 'bg-verify-teal text-white shadow-sm font-semibold',
            accentIcon: 'bg-verify-teal text-white',
        },
        agent: {
            brandTag: 'Agent Operations',
            brandBadge: 'bg-blue-50 text-agent-blue border-blue-200/80',
            activePill: 'bg-agent-blue text-white shadow-sm font-semibold',
            accentIcon: 'bg-agent-blue text-white',
        },
        admin: {
            brandTag: 'Administration Ledger',
            brandBadge: 'bg-amber-50 text-amber-900 border-amber-200/80',
            activePill: 'bg-claim-rust text-white shadow-sm font-semibold',
            accentIcon: 'bg-claim-rust text-white',
        }
    }[role] || {
        brandTag: 'Portal',
        brandBadge: 'bg-slate-100 text-slate-700 border-slate-200',
        activePill: 'bg-ink text-white shadow-sm font-semibold',
        accentIcon: 'bg-ink text-white',
    };

    return (
        <header className="bg-surface/95 backdrop-blur-md border-b border-slate-border sticky top-0 z-40 shadow-xs">
            <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-14 flex items-center justify-between gap-4">
                {/* Brand & Role Tag */}
                <div className="flex items-center gap-5 shrink-0">
                    <Link to="/" className="flex items-center gap-2.5 group">
                        <div className={`w-8 h-8 rounded-lg flex items-center justify-center shadow-xs transition-transform group-hover:scale-105 ${roleConfig.accentIcon}`}>
                            <FileCheck2 className="w-4 h-4" />
                        </div>
                        <div className="flex items-baseline gap-2">
                            <span className="font-sans text-base font-bold text-ink tracking-tight">
                                ClaimsPro
                            </span>
                            <span className="hidden lg:inline-block text-[11px] text-slate/80 font-medium tracking-tight">
                                / {roleConfig.brandTag}
                            </span>
                        </div>
                    </Link>

                    {/* Navigation Bar */}
                    <nav className="hidden md:flex items-center gap-1 overflow-x-auto no-scrollbar py-1">
                        {role === 'agent' && (
                            <>
                                <Link
                                    to="/agent"
                                    className={`px-3 py-1.5 rounded-md text-xs whitespace-nowrap transition-all ${
                                        isActive('/agent') 
                                            ? roleConfig.activePill 
                                            : 'text-slate hover:text-ink hover:bg-slate-100/70 font-medium'
                                    }`}
                                >
                                    Claims Queue
                                </Link>
                            </>
                        )}

                        {role === 'admin' && (
                            <>
                                {[
                                    { section: 'analytics', label: 'Overview' },
                                    { section: 'agents',    label: 'Staff & Agents' },
                                    { section: 'products',  label: 'Products' },
                                    { section: 'policies',  label: 'Policies' },
                                    { section: 'audit',     label: 'Audit Trail' },
                                    { section: 'ai',        label: 'AI Quality' },
                                    { section: 'ratings',   label: 'Agent Ratings' },
                                ].map(({ section, label }) => {
                                    const params = new URLSearchParams(location.search);
                                    const active = params.get('section') === section ||
                                        (!params.get('section') && section === 'analytics');
                                    return (
                                        <Link
                                            key={section}
                                            to={`/admin?section=${section}`}
                                            className={`px-2.5 py-1.5 rounded-md text-xs whitespace-nowrap transition-all ${
                                                active 
                                                    ? roleConfig.activePill 
                                                    : 'text-slate hover:text-ink hover:bg-slate-100/70 font-medium'
                                            }`}
                                        >
                                            {label}
                                        </Link>
                                    );
                                })}
                            </>
                        )}
                    </nav>
                </div>

                {/* User menu & Actions */}
                <div className="flex items-center gap-3 shrink-0">
                    {/* Role badge */}
                    <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider border shadow-2xs ${roleConfig.brandBadge}`}>
                        {role}
                    </span>

                    {/* Notifications */}
                    <div className="relative">
                        <button
                            onClick={() => setNotificationsOpen(!notificationsOpen)}
                            className="p-1.5 text-slate hover:text-ink hover:bg-slate-100 rounded-md transition-colors"
                            aria-label="System notifications"
                        >
                            <Bell className="w-4 h-4" />
                        </button>

                        {notificationsOpen && (
                            <div className="absolute right-0 mt-2 w-72 bg-surface border border-slate-border rounded-lg shadow-lg py-1 z-50">
                                <div className="px-3 py-1.5 border-b border-slate-border text-[11px] font-semibold text-slate uppercase tracking-wider">
                                    System Status
                                </div>
                                <div className="px-3 py-2.5 text-xs text-slate hover:bg-slate-50 flex gap-2">
                                    <CheckCircle2 className="w-4 h-4 text-verify-teal shrink-0 mt-0.5" />
                                    <div>
                                        <p className="font-semibold text-ink">Verification Engine Active</p>
                                        <p className="text-[11px] text-slate mt-0.5">Audit logging enabled</p>
                                    </div>
                                </div>
                            </div>
                        )}
                    </div>

                    {/* Profile Dropdown */}
                    <div className="relative">
                        <button
                            onClick={() => setDropdownOpen(!dropdownOpen)}
                            className="flex items-center gap-2 py-1 px-2 rounded-lg text-ink hover:bg-slate-100/80 border border-transparent hover:border-slate-border/80 transition-all"
                        >
                            <div className="w-7 h-7 rounded-full bg-slate-800 text-white flex items-center justify-center font-bold text-xs shadow-xs">
                                {profile?.full_name?.charAt(0) || user?.email?.charAt(0) || 'U'}
                            </div>
                            <span className="text-xs font-medium text-slate-700 hidden sm:inline-block max-w-[130px] truncate">
                                {user?.email}
                            </span>
                            <ChevronDown className="w-3.5 h-3.5 text-slate" />
                        </button>

                        {dropdownOpen && (
                            <div className="absolute right-0 mt-2 w-60 bg-surface border border-slate-border rounded-lg shadow-lg py-1 z-50">
                                <div className="px-3 py-2 border-b border-slate-border">
                                    <p className="text-xs font-semibold text-ink truncate">{profile?.full_name || 'Staff'}</p>
                                    <p className="text-[11px] text-slate truncate mt-0.5">{user?.email}</p>
                                </div>
                                {role === 'admin' && (
                                    <button
                                        onClick={handleClearClaimHistory}
                                        disabled={isClearingHistory}
                                        className="w-full text-left px-3 py-2 text-xs text-status-rejected hover:bg-red-50 flex items-center gap-2 transition-colors font-medium disabled:opacity-60"
                                    >
                                        <Trash2 className="w-3.5 h-3.5" />
                                        {isClearingHistory ? 'Clearing claim history…' : 'Clear claim history'}
                                    </button>
                                )}
                                <button
                                    onClick={handleLogout}
                                    className="w-full text-left px-3 py-2 text-xs text-status-rejected hover:bg-red-50 flex items-center gap-2 transition-colors font-medium"
                                >
                                    <LogOut className="w-3.5 h-3.5" />
                                    Sign out
                                </button>
                            </div>
                        )}
                    </div>
                </div>
            </div>
        </header>
    );
};
