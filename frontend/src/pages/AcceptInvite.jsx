import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { Lock, CheckCircle2, AlertCircle, KeyRound } from 'lucide-react';

export const AcceptInvite = () => {
    const { updatePassword, profile, role } = useAuth();
    const navigate = useNavigate();

    const [password, setPassword] = useState('');
    const [confirmPassword, setConfirmPassword] = useState('');
    const [error, setError] = useState('');
    const [loading, setLoading] = useState(false);
    const [success, setSuccess] = useState(false);

    const handleSubmit = async (e) => {
        e.preventDefault();
        setError('');

        if (password.length < 8) {
            setError('Password must be at least 8 characters long.');
            return;
        }
        if (password !== confirmPassword) {
            setError('Passwords do not match.');
            return;
        }

        setLoading(true);
        try {
            await updatePassword(password);
            setSuccess(true);
            setTimeout(() => {
                if (role === 'admin') navigate('/admin', { replace: true });
                else if (role === 'agent') navigate('/agent', { replace: true });
                else navigate('/orders', { replace: true });
            }, 1500);
        } catch (err) {
            setError(err.message || 'Failed to update password');
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="min-h-screen bg-paper flex items-center justify-center p-6 text-ink">
            <div className="w-full max-w-md">
                <div className="mb-6 flex items-center gap-3">
                    <div className="w-10 h-10 rounded-md bg-claim-rust flex items-center justify-center text-white">
                        <KeyRound className="w-5 h-5" />
                    </div>
                    <div>
                        <h1 className="font-serif text-2xl font-semibold text-ink leading-tight">ClaimsPro</h1>
                        <p className="text-xs text-slate">Staff Credential Setup</p>
                    </div>
                </div>

                <div className="ledger-card p-6 sm:p-8">
                    <div className="mb-6">
                        <h2 className="font-serif text-xl font-medium text-ink">Set permanent password</h2>
                        <p className="text-sm text-slate mt-1">
                            Welcome {profile?.full_name || 'Staff'}. Establish your permanent key to unlock portal access.
                        </p>
                    </div>

                    {success ? (
                        <div className="py-6 text-left">
                            <div className="flex items-center gap-2.5 text-verify-teal mb-2">
                                <CheckCircle2 className="w-5 h-5" />
                                <h3 className="text-base font-medium">Password Updated</h3>
                            </div>
                            <p className="text-sm text-slate">Redirecting to your portal ledger...</p>
                        </div>
                    ) : (
                        <form onSubmit={handleSubmit} className="space-y-4">
                            {error && (
                                <div className="bg-red-50 border border-status-rejected/30 text-status-rejected px-3.5 py-2.5 rounded-md flex items-start gap-2.5 text-sm">
                                    <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
                                    <span>{error}</span>
                                </div>
                            )}

                            <div>
                                <label className="block text-sm font-medium text-ink mb-1.5">
                                    New Permanent Password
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
                                        className="block w-full pl-9 pr-3 py-2 bg-surface border border-slate-border text-ink text-sm rounded-md placeholder-slate/50 focus:border-claim-rust focus:outline-none"
                                        placeholder="Min 8 characters"
                                    />
                                </div>
                            </div>

                            <div>
                                <label className="block text-sm font-medium text-ink mb-1.5">
                                    Confirm Permanent Password
                                </label>
                                <div className="relative">
                                    <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none text-slate">
                                        <Lock className="h-4 w-4" />
                                    </div>
                                    <input
                                        type="password"
                                        required
                                        value={confirmPassword}
                                        onChange={(e) => setConfirmPassword(e.target.value)}
                                        className="block w-full pl-9 pr-3 py-2 bg-surface border border-slate-border text-ink text-sm rounded-md placeholder-slate/50 focus:border-claim-rust focus:outline-none"
                                        placeholder="Re-enter password"
                                    />
                                </div>
                            </div>

                            <button
                                type="submit"
                                disabled={loading}
                                className="w-full mt-2 py-2.5 px-4 bg-ink hover:bg-black text-white text-sm font-medium rounded-md transition-colors disabled:opacity-50"
                            >
                                {loading ? 'Saving...' : 'Set Password and Enter'}
                            </button>
                        </form>
                    )}
                </div>
            </div>
        </div>
    );
};
