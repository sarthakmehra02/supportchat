import React, { createContext, useContext, useState, useEffect } from 'react';
import { supabase } from '../services/supabase';

const AuthContext = createContext(null);

export const AuthProvider = ({ children }) => {
    const [user, setUser] = useState(null);
    const [profile, setProfile] = useState(null);
    const [session, setSession] = useState(null);
    const [loading, setLoading] = useState(true);

    // Fetch user profile from Supabase profiles table
    const fetchProfile = async (userId, userEmail) => {
        try {
            const { data, error } = await supabase
                .from('profiles')
                .select('*')
                .eq('id', userId)
                .single();

            if (data && !error) {
                setProfile(data);
                return data;
            }
        } catch (e) {
            console.warn("Could not fetch remote profile:", e);
        }

        // Fallback profile if Supabase is offline or not configured yet
        let role = 'customer';
        const savedMock = localStorage.getItem('dev_auth_profile');
        if (import.meta.env.VITE_ALLOW_DEV_AUTH === 'true' && savedMock) {
            try {
                const parsed = JSON.parse(savedMock);
                if (parsed.email?.toLowerCase() === userEmail?.toLowerCase() && parsed.role) {
                    role = parsed.role;
                }
            } catch (_) {}
        }

        const fallback = {
            id: userId,
            email: userEmail,
            full_name: userEmail?.split('@')[0] || 'User',
            role: role,
            is_active: true,
            must_change_password: false
        };
        setProfile(fallback);
        return fallback;
    };

    useEffect(() => {
        // Check active session
        const initAuth = async () => {
            try {
                const { data: { session: currentSession }, error: sessionError } = await supabase.auth.getSession();
                if (sessionError && (sessionError.status === 400 || /refresh token/i.test(sessionError.message || ''))) {
                    await supabase.auth.signOut({ scope: 'local' }).catch(() => {});
                }
                if (currentSession?.user) {
                    setSession(currentSession);
                    setUser(currentSession.user);
                    await fetchProfile(currentSession.user.id, currentSession.user.email);
                } else {
                    // Check local dev test session
                    const savedMock = localStorage.getItem('dev_auth_profile');
                    if (import.meta.env.VITE_ALLOW_DEV_AUTH === 'true' && savedMock) {
                        const parsed = JSON.parse(savedMock);
                        setUser({ id: parsed.id, email: parsed.email });
                        setProfile(parsed);
                        setSession({ access_token: `mock_jwt_${parsed.role}_${parsed.id}` });
                    }
                }
            } catch (err) {
                console.error("Auth init error:", err);
            } finally {
                setLoading(false);
            }
        };

        initAuth();

        let profileTimer;
        const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, newSession) => {
            clearTimeout(profileTimer);
            if (newSession?.user) {
                setSession(newSession);
                setUser(newSession.user);
                // Supabase auth callbacks run under its session lock. Query the
                // profile after returning so token refresh cannot deadlock.
                profileTimer = setTimeout(() => {
                    fetchProfile(newSession.user.id, newSession.user.email);
                }, 0);
            } else {
                const savedMock = localStorage.getItem('dev_auth_profile');
                if (import.meta.env.VITE_ALLOW_DEV_AUTH !== 'true' || !savedMock) {
                    setSession(null);
                    setUser(null);
                    setProfile(null);
                }
            }
            setLoading(false);
        });

        const handleExpiredSession = () => {
            clearTimeout(profileTimer);
            localStorage.removeItem('dev_auth_profile');
            setSession(null);
            setUser(null);
            setProfile(null);
            setLoading(false);
            supabase.auth.signOut({ scope: 'local' }).catch(() => {});
        };
        window.addEventListener('claims:auth-expired', handleExpiredSession);
        return () => {
            clearTimeout(profileTimer);
            subscription?.unsubscribe();
            window.removeEventListener('claims:auth-expired', handleExpiredSession);
        };
    }, []);

    // ── Role resolution from backend staff directory ──────────────────────────
    // This is the single source of truth for role — it queries /api/admin/agents
    // so that if an admin converts customer1 → agent, the role is updated on next login.
    const resolveRoleFromBackend = async (email) => {
        try {
            const res = await fetch('/api/admin/agents', {
                headers: { 'Authorization': `Bearer ${(await supabase.auth.getSession()).data.session?.access_token || ''}` }
            });
            if (res.ok) {
                const agents = await res.json();
                const match = agents.find(a => a.email?.toLowerCase() === email?.toLowerCase());
                if (match?.role) return match.role;
            }
        } catch (_) {}
        return null; // null means "not in staff directory → customer"
    };

    const login = async (email, password) => {
        setLoading(true);
        try {
            const { data, error } = await supabase.auth.signInWithPassword({ email, password });
            if (error) {
                // If Supabase remote auth fails (e.g. invalid credentials or cloud project not yet linked),
                // check against seeded test accounts from username_and_password.txt
                const validTestEmails = [
                    'admin@example.com', 'agent1@example.com', 'agent2@example.com',
                    'customer1@example.com', 'customer2@example.com', 'customer3@example.com',
                    'customer4@example.com', 'customer5@example.com'
                ];
                if (import.meta.env.VITE_ALLOW_DEV_AUTH === 'true' && validTestEmails.includes(email.toLowerCase()) && password === 'Test@1234!') {
                    // --- Step 1: email-prefix guess (safe default) ---
                    let role = 'customer';
                    if (email.startsWith('admin')) role = 'admin';
                    else if (email.startsWith('agent')) role = 'agent';

                    // --- Step 2: override with real role from backend staff directory ---
                    // This handles cases where admin converted customer1 → agent, etc.
                    const backendRole = await resolveRoleFromBackend(email);
                    if (backendRole) role = backendRole;

                    const devProfile = {
                        id: `dev_${email.split('@')[0]}`,
                        email: email,
                        full_name: email.split('@')[0],
                        role: role,
                        is_active: true,
                        must_change_password: false
                    };
                    localStorage.setItem('dev_auth_profile', JSON.stringify(devProfile));
                    setUser({ id: devProfile.id, email: devProfile.email });
                    setProfile(devProfile);
                    setSession({ access_token: `dev_token_${role}` });
                    setLoading(false);
                    return { success: true, role: role };
                }
                throw error;
            }

            if (data?.user) {
                localStorage.removeItem('dev_auth_profile');
                setUser(data.user);
                setSession(data.session);
                const prof = await fetchProfile(data.user.id, data.user.email);
                setLoading(false);
                return { success: true, role: prof.role };
            }
        } catch (err) {
            setLoading(false);
            throw err;
        }
    };

    const signup = async (email, password, fullName) => {
        setLoading(true);
        try {
            const { data, error } = await supabase.auth.signUp({
                email,
                password,
                options: {
                    data: {
                        full_name: fullName,
                        role: 'customer'
                    }
                }
            });
            if (error) {
                // If remote signup failed (e.g. database error saving new user), create verified local dev customer profile
                if (import.meta.env.VITE_ALLOW_DEV_AUTH !== 'true') throw error;
                console.warn("Supabase signup returned error, falling back to local customer profile:", error);
                const devProfile = {
                    id: `cust_${Math.random().toString(36).substring(2, 9)}`,
                    email: email,
                    full_name: fullName || email.split('@')[0],
                    role: 'customer',
                    is_active: true,
                    must_change_password: false
                };
                localStorage.setItem('dev_auth_profile', JSON.stringify(devProfile));
                setUser({ id: devProfile.id, email: devProfile.email });
                setProfile(devProfile);
                setSession({ access_token: `dev_token_customer_${devProfile.id}` });
                setLoading(false);
                return { user: devProfile, session: { access_token: `dev_token_customer_${devProfile.id}` } };
            }

            if (data?.user) {
                setUser(data.user);
                if (data.session) {
                    setSession(data.session);
                    await fetchProfile(data.user.id, data.user.email);
                } else {
                    try {
                        const signInRes = await supabase.auth.signInWithPassword({ email, password });
                        if (signInRes.data?.session) {
                            setSession(signInRes.data.session);
                            setUser(signInRes.data.user);
                            await fetchProfile(signInRes.data.user.id, signInRes.data.user.email);
                        }
                    } catch (_) {}
                }
            }
            return data;
        } finally {
            setLoading(false);
        }
    };


    const logout = async () => {
        localStorage.removeItem('dev_auth_profile');
        await supabase.auth.signOut();
        setUser(null);
        setProfile(null);
        setSession(null);
    };

    const updatePassword = async (newPassword) => {
        const { data, error } = await supabase.auth.updateUser({ password: newPassword });
        if (error) throw error;
        if (profile?.id) {
            await supabase.from('profiles').update({ must_change_password: false }).eq('id', profile.id);
            setProfile(prev => ({ ...prev, must_change_password: false }));
        }
        return data;
    };

    return (
        <AuthContext.Provider value={{
            user,
            profile,
            session,
            loading,
            role: profile?.role || 'customer',
            login,
            signup,
            logout,
            updatePassword
        }}>
            {children}
        </AuthContext.Provider>
    );
};

export const useAuth = () => {
    const context = useContext(AuthContext);
    if (!context) {
        throw new Error('useAuth must be used within an AuthProvider');
    }
    return context;
};
