import assert from 'node:assert/strict';
import { readFileSync, statSync } from 'node:fs';

const build = new URL('./e2e_test_dist/', import.meta.url);
const html = readFileSync(new URL('index.html', build), 'utf8');
const mode = process.argv[2];
if (mode === 'favicon') {
    assert.match(readFileSync(new URL('favicon.svg', build), 'utf8'), /<svg\b/);
} else {
    const entryPath = html.match(/<script[^>]*src="([^\"]+\.js)"/)?.[1]?.replace(/^\//, '');
    assert.ok(entryPath, 'Production JavaScript entry was not found');
    const entry = new URL(entryPath, build);
    if (mode === 'demo') assert.doesNotMatch(readFileSync(entry, 'utf8'), /Demo Accounts/);
    else if (mode === 'size') assert.ok(statSync(entry).size <= 500_000, 'Initial JavaScript bundle exceeds 500 kB');
    else throw new Error('Unknown artifact assertion');
}
