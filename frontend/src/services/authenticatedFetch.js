// Retry rejected sessions once; concurrent requests share a token refresh.
export function createAuthenticatedFetch({ auth, fetchImpl = fetch, getDevToken = () => null, onExpired = () => {} }) {
    let refreshing = null;
    const temporaryAuthError = (error) => error?.name === 'AuthRetryableFetchError' || error?.status >= 500;
    const expired = () => {
        onExpired();
        const error = new Error('Your session has expired. Please sign in again.');
        error.status = 401;
        throw error;
    };
    return async (url, options = {}) => {
        const { data, error } = await auth.getSession();
        if (error) {
            if (temporaryAuthError(error)) throw error;
            return expired();
        }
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
            const refreshed = await refreshing;
            if (temporaryAuthError(refreshed.error)) throw refreshed.error;
            if (refreshed.error || !refreshed.data?.session?.access_token) return expired();
            nextToken = refreshed.data.session.access_token;
        }
        const retry = await send(nextToken);
        if (retry.status === 401) return expired();
        return retry;
    };
}
