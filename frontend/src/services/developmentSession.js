export const developmentAuth = import.meta.env.DEV && import.meta.env.VITE_ALLOW_DEV_AUTH === 'true';
const storageKey = 'dev_auth_session';

export function readDevelopmentSession() {
    if (!developmentAuth) return null;
    try {
        const session = JSON.parse(localStorage.getItem(storageKey));
        return session?.access_token?.startsWith('dev_session_') && session?.user?.id ? session : null;
    } catch (_) {
        return null;
    }
}

export function saveDevelopmentSession(session) {
    if (session) localStorage.setItem(storageKey, JSON.stringify(session));
    else localStorage.removeItem(storageKey);
}
