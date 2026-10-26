import React, { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { Mail, Lock, User, AlertCircle, FileCheck2 } from 'lucide-react';

export const Signup = () => {
    const { signup } = useAuth();
    const navigate = useNavigate();

    const [fullName, setFullName] = useState('');
    const [email, setEmail] = useState('');
    const [password, setPassword] = useState('');
    const [error, setError] = useState('');
    const [loading, setLoading] = useState(false);

    const handleSubmit = async (e) => {
        e.preventDefault();
        setError('');
        setLoading(true);

        try {
            await signup(email, password, fullName);
            navigate('/orders', { replace: true });
        } catch (err) {
            setError(err.message || 'Failed to create account');
        } finally {
            setLoading(false);
        }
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
                        <h2 className="font-serif text-xl font-medium text-ink">Create customer account</h2>
                        <p className="text-sm text-slate mt-1">Review orders, submit claims, and inspect case audit trails</p>
                    </div>

                    {error && (
                        <div className="mb-5 bg-red-50 border border-status-rejected/30 text-status-rejected px-3.5 py-2.5 rounded-md flex items-start gap-2.5 text-sm">
                            <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
                            <span>{error}</span>
                        </div>
                    )}

                    <form onSubmit={handleSubmit} className="space-y-4">
                        <div>
                            <label className="block text-sm font-medium text-ink mb-1.5">
                                Full Name
                            </label>
                            <div className="relative">
                                <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slate">
                                    <User className="h-4 w-4" />
                                </div>
                                <input
                                    type="text"
                                    required
                                    value={fullName}
                                    onChange={(e) => setFullName(e.target.value)}
                                    className="block w-full pl-9 pr-3 py-2 bg-surface border border-slate-border text-ink text-sm rounded-md placeholder-slate/50 focus:border-verify-teal focus:outline-none"
                                    placeholder="Jane Doe"
                                />
                            </div>
                        </div>

                        <div>
                            <label className="block text-sm font-medium text-ink mb-1.5">
                                Email address
                            </label>
                            <div className="relative">
                                <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slate">
                                    <Mail className="h-4 w-4" />
                                </div>
                                <input
                                    type="email"
                                    required
                                    value={email}
                                    onChange={(e) => setEmail(e.target.value)}
                                    className="block w-full pl-9 pr-3 py-2 bg-surface border border-slate-border text-ink text-sm rounded-md placeholder-slate/50 focus:border-verify-teal focus:outline-none"
                                    placeholder="jane@example.com"
                                />
                            </div>
                        </div>

                        <div>
                            <label className="block text-sm font-medium text-ink mb-1.5">
                                Password
                            </label>
                            <div className="relative">
                                <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slate">
                                    <Lock className="h-4 w-4" />
                                </div>
                                <input
                                    type="password"
                                    required
                                    value={password}
                                    onChange={(e) => setPassword(e.target.value)}
                                    className="block w-full pl-9 pr-3 py-2 bg-surface border border-slate-border text-ink text-sm rounded-md placeholder-slate/50 focus:border-verify-teal focus:outline-none"
                                    placeholder="Minimum 6 characters"
                                />
                            </div>
                        </div>

                        <button
                            type="submit"
                            disabled={loading}
                            className="w-full mt-2 py-2.5 px-4 bg-verify-teal hover:bg-verify-teal-hover text-white text-sm font-medium rounded-md transition-colors disabled:opacity-50"
                        >
                            {loading ? 'Registering...' : 'Create Account'}
                        </button>
                    </form>

                    <div className="mt-6 pt-4 border-t border-slate-border text-left">
                        <Link to="/login" className="text-xs text-verify-teal hover:underline font-medium">
                            Already have an account? Sign in
                        </Link>
                    </div>
                </div>
            </div>
        </div>
    );
};
