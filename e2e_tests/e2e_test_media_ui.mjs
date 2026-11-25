import assert from 'node:assert/strict';
import { chromium } from 'playwright';

const origin = 'http://127.0.0.1:4173';
const supabase = 'http://127.0.0.1:59991';
const claimId = 'e2e_test_media_claim';
const photoPath = '/api/media/images/e2e_test_photo.png';
const signedPath = '/e2e_test_signed_photo.svg';
const user = { id: 'e2e_test_agent', email: 'e2e_test_agent@example.invalid', role: 'authenticated',
    aud: 'authenticated', app_metadata: { provider: 'email' }, user_metadata: {} };
const part = value => Buffer.from(JSON.stringify(value)).toString('base64url');
const exp = Math.floor(Date.now() / 1000) + 3600;
const accessToken = `${part({ alg: 'HS256' })}.${part({ sub: user.id, exp })}.e2e_test_signature`;
const session = { user, access_token: accessToken, refresh_token: 'e2e_test_refresh', token_type: 'bearer', expires_at: exp, expires_in: 3600 };
const claim = { id: claimId, product_name: 'e2e_test_product', order_id: 'e2e_test_order',
    status: 'flagged', fraud_score: 20, fraud_flags: [], image_url: photoPath, created_at: new Date().toISOString() };

const browser = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe' });
try {
    const context = await browser.newContext({ serviceWorkers: 'block' });
    await context.addInitScript(({ base, session }) => {
        if (location.origin === base) localStorage.setItem('sb-127-auth-token', JSON.stringify(session));
    }, { base: origin, session });
    let signedWithBearer = false;
    let imageWithBearer = false;
    let directRequests = 0;
    await context.route('**/*', async route => {
        const req = route.request();
        const url = new URL(req.url());
        const json = data => route.fulfill({ json: data, headers: { 'access-control-allow-origin': '*', 'access-control-allow-headers': '*' } });
        if (url.origin === supabase && url.pathname.endsWith('/profiles')) return json({ ...user, role: 'agent', is_active: true });
        if (url.origin !== origin) return route.abort();
        if (url.pathname === photoPath) {
            directRequests += 1;
            return route.fulfill({ status: 401 });
        }
        if (url.pathname === photoPath.replace('/api/media/', '/api/media-link/')) {
            signedWithBearer = req.headers().authorization === `Bearer ${accessToken}` && url.searchParams.get('claim_id') === claimId;
            return signedWithBearer ? json({ url: origin + signedPath }) : route.fulfill({ status: 403 });
        }
        if (url.pathname === signedPath) {
            imageWithBearer = Boolean(req.headers().authorization);
            return route.fulfill({ contentType: 'image/svg+xml', body: '<svg xmlns="http://www.w3.org/2000/svg" width="3" height="3"/>' });
        }
        if (url.pathname === '/api/agent/claims') return json([claim]);
        if (url.pathname.endsWith('/context')) return json({ claim, messages: [], order: {} });
        if (url.pathname.endsWith('/lock')) return json({ agent_id: user.id });
        return route.continue();
    });
    const page = await context.newPage();
    await page.goto(origin + '/agent');
    const photo = page.getByAltText('Customer-uploaded evidence photo');
    await photo.waitFor({ timeout: 8000 });
    await page.waitForFunction(() => document.querySelector('img[alt="Customer-uploaded evidence photo"]')?.naturalWidth > 0, null, { timeout: 8000 });
    assert.equal(signedWithBearer, true);
    assert.equal(imageWithBearer, false);
    assert.equal(directRequests, 0);
    console.log('Agent evidence preview loaded via the authorized claim link.');
} finally {
    await browser.close();
}
