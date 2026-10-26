import React, { useState } from 'react';
import { useNavigate, useLocation, Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { Mail, Lock, AlertCircle, FileCheck2 } from 'lucide-react';

export const Login = () => {
    const { login } = useAuth();
    const navigate = useNavigate();
    const location = useLocation();

    const [email, setEmail] = useState('');
    const [password, setPassword] = useState('');
    const [error, setError] = useState('');
    const [loading, setLoading] = useState(false);

    const from = location.state?.from?.pathname || null;

    const handleSubmit = async (e) => {
        e.preventDefault();
        setError('');
        setLoading(true);

        try {
            const res = await login(email, password);
            if (from) {
                navigate(from, { replace: true });
            } else if (res.role === 'admin') {
                navigate('/admin', { replace: true });
            } else if (res.role === 'agent') {
                navigate('/agent', { replace: true });
            } else {
                navigate('/orders', { replace: true });
            }
        } catch (err) {
            setError(err.message || 'Invalid email or password');
        } finally {
            setLoading(false);
        }
    };

    const fillDemo = (demoEmail) => {
        setEmail(demoEmail);
        setPassword('Test@1234!');
    };

    return (
        <div className="min-h-screen bg-paper flex items-center justify-center p-6 text-ink">
            <div className="w-full max-w-md">
                {/* Ledger Brand Header */}
                <div className="mb-6 flex items-center gap-3">
                    <div className="w-10 h-10 rounded-md bg-verify-teal flex items-center justify-center text-white">
                        <FileCheck2 className="w-5 h-5" />
                    </div>
                    <div>
                        <h1 className="font-serif text-2xl font-semibold text-ink leading-tight">ClaimsPro</h1>
                        <p className="text-xs text-slate">Claims Verification & Resolution Ledger</p>
                    </div>
                </div>

                {/* Flat Hairline Card */}
                <div className="ledger-card p-6 sm:p-8">
                    <div className="mb-6">
                        <h2 className="font-serif text-xl font-medium text-ink">Sign in to your account</h2>
                        <p className="text-sm text-slate mt-1">Access orders, evidence files, and resolution records</p>
                    </div>

                    {error && (
                        <div className="mb-5 bg-red-50 border border-status-rejected/30 text-status-rejected px-3.5 py-2.5 rounded-md flex items-start gap-2.5 text-sm">
                            <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
                            <span>{error}</span>
                        </div>
                    )}

                    <form onSubmit={handleSubmit} className="space-y-4">
                        <div>
                            <label className="block text-sm font-medium text-ink mb-1.5" htmlFor="login-email">
                                Email address
                            </label>
                            <div className="relative">
                                <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slate">
                                    <Mail className="h-4 w-4" />
                                </div>
                                <input
                                    id="login-email"
                                    type="email"
                                    required
                                    value={email}
                                    onChange={(e) => setEmail(e.target.value)}
                                    className="block w-full pl-9 pr-3 py-2 bg-surface border border-slate-border text-ink text-sm rounded-md placeholder-slate/50 focus:border-verify-teal focus:outline-none"
                                    placeholder="name@example.com"
                                />
                            </div>
                        </div>

                        <div>
                            <label className="block text-sm font-medium text-ink mb-1.5" htmlFor="login-password">
                                Password
                            </label>
                            <div className="relative">
                                <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slate">
                                    <Lock className="h-4 w-4" />
                                </div>
                                <input
                                    id="login-password"
                                    type="password"
                                    required
                                    value={password}
                                    onChange={(e) => setPassword(e.target.value)}
                                    className="block w-full pl-9 pr-3 py-2 bg-surface border border-slate-border text-ink text-sm rounded-md placeholder-slate/50 focus:border-verify-teal focus:outline-none"
                                    placeholder="••••••••••••"
                                />
                            </div>
                        </div>

                        <button
                            id="login-submit-btn"
                            type="submit"
                            disabled={loading}
                            className="w-full mt-2 py-2.5 px-4 bg-verify-teal hover:bg-verify-teal-hover text-white text-sm font-medium rounded-md transition-colors disabled:opacity-50"
                        >
                            {loading ? 'Authenticating...' : 'Sign in'}
                        </button>
                    </form>

                    {/* Quick fill accounts for testing */}
                    <div className="mt-6 pt-5 border-t border-slate-border">
                        <p className="text-xs font-medium text-slate mb-2.5">
                            Demo Accounts
                        </p>
                        <div className="grid grid-cols-3 gap-2">
                            <button
                                type="button"
                                onClick={() => fillDemo('customer1@example.com')}
                                className="text-left px-2.5 py-2 border border-slate-border rounded-md hover:bg-slate-hover transition-colors"
                            >
                                <span className="block text-xs font-medium text-verify-teal">Customer</span>
                                <span className="block text-[11px] font-mono text-slate truncate">customer1</span>
                            </button>
                            <button
                                type="button"
                                onClick={() => fillDemo('agent1@example.com')}
                                className="text-left px-2.5 py-2 border border-slate-border rounded-md hover:bg-slate-hover transition-colors"
                            >
                                <span className="block text-xs font-medium text-agent-blue">Agent</span>
                                <span className="block text-[11px] font-mono text-slate truncate">agent1</span>
                            </button>
                            <button
                                type="button"
                                onClick={() => fillDemo('admin@example.com')}
                                className="text-left px-2.5 py-2 border border-slate-border rounded-md hover:bg-slate-hover transition-colors"
                            >
                                <span className="block text-xs font-medium text-claim-rust">Admin</span>
                                <span className="block text-[11px] font-mono text-slate truncate">admin</span>
                            </button>
                        </div>
                    </div>

                    <div className="mt-6 pt-4 border-t border-slate-border text-left">
                        <Link to="/signup" className="text-xs text-verify-teal hover:underline font-medium">
                            Need a customer account? Register here
                        </Link>
                    </div>
                </div>
            </div>
        </div>
    );
};
