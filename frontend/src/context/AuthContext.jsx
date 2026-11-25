import React, { createContext, useContext, useState, useEffect } from 'react';
import { supabase } from '../services/supabase';
import { api } from '../services/api';
import { developmentAuth, readDevelopmentSession, saveDevelopmentSession } from '../services/developmentSession';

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

        const fallback = {
            id: userId,
            email: userEmail,
            full_name: userEmail?.split('@')[0] || 'User',
            role: 'customer',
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
                    const local = readDevelopmentSession();
                    if (local) {
                        setUser(local.user);
                        setProfile(local.user);
                        setSession(local);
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
                if (!readDevelopmentSession()) {
                    setSession(null);
                    setUser(null);
                    setProfile(null);
                }
            }
            setLoading(false);
        });

        const handleExpiredSession = () => {
            clearTimeout(profileTimer);
            saveDevelopmentSession(null);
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

    const login = async (email, password) => {
        setLoading(true);
        try {
            const { data, error } = await supabase.auth.signInWithPassword({ email, password });
            if (error) {
                if (!developmentAuth) throw error;
                const { token, agent } = await api.loginAgent(email, password);
                const local = { access_token: token, user: agent };
                saveDevelopmentSession(local);
                setUser(agent);
                setProfile(agent);
                setSession(local);
                return { success: true, role: agent.role };
            }
            if (data?.user) {
                saveDevelopmentSession(null);
                setUser(data.user);
                setSession(data.session);
                const profile = await fetchProfile(data.user.id, data.user.email);
                return { success: true, role: profile.role };
            }
        } finally {
            setLoading(false);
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
            if (error) throw error;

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
        saveDevelopmentSession(null);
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
