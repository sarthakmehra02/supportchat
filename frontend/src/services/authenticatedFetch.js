// Retry rejected sessions once; concurrent requests share a token refresh.
export function createAuthenticatedFetch({ auth, fetchImpl = fetch, getDevToken = () => null, onExpired = () => {} }) {
    let refreshing = null;
    let expiryHandled = false;
    const temporaryAuthError = (error) => error?.name === 'AuthRetryableFetchError' || error?.status >= 500;
    const invalidRefresh = error => error?.status === 400 || /invalid.*refresh|refresh token.*(expired|invalid|not found)/i.test(error?.message || '');
    const expired = () => {
        if (!expiryHandled) {
            expiryHandled = true;
            Promise.resolve(auth.signOut?.({ scope: 'local' })).catch(() => {});
            onExpired();
        }
        const error = new Error('Your session has expired. Please sign in again.');
        error.status = 401;
        throw error;
    };
    return async (url, options = {}) => {
        const { data, error } = await auth.getSession();
        if (error) {
            if (temporaryAuthError(error)) throw error;
            if (invalidRefresh(error)) return expired();
            return expired();
        }
        if (data?.session) expiryHandled = false;
        const devToken = getDevToken();
        const token = data?.session?.access_token || devToken;
        if (!token) return expired();
        const isFormData = typeof FormData !== 'undefined' && options.body instanceof FormData;
        const send = (accessToken) => fetchImpl(url, {
            ...options,
            headers: { ...(isFormData ? {} : { 'Content-Type': 'application/json' }), ...options.headers, Authorization: `Bearer ${accessToken}` },
        });
        const response = await send(token);
        if (response.status !== 401) return response;
        if (devToken && token === devToken) return expired();

        // A different request may already have refreshed the rejected token.
        const latest = await auth.getSession();
        let nextToken = latest.data?.session?.access_token;
        if (!nextToken || nextToken === token) {
            if (!refreshing) {
                refreshing = auth.refreshSession().finally(() => { refreshing = null; });
            }
            let refreshed;
            try {
                refreshed = await refreshing;
            } catch (refreshError) {
                if (temporaryAuthError(refreshError)) throw refreshError;
                return expired();
            }
            if (temporaryAuthError(refreshed.error)) throw refreshed.error;
            if (invalidRefresh(refreshed.error)) return expired();
            if (refreshed.error || !refreshed.data?.session?.access_token) return expired();
            nextToken = refreshed.data.session.access_token;
        }
        const retry = await send(nextToken);
        if (retry.status === 401) return expired();
        return retry;
    };
}
