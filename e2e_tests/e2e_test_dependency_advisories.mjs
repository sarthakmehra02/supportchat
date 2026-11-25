import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const minimum = {
    'source-map-js': [1, 2, 4],
    vite: [8, 3, 8],
    esbuild: [0, 25, 0],
    'postcss-selector-parser': [6, 1, 5],
    'react-router': [7, 18, 7],
    'react-router-dom': [7, 18, 7],
};
const dependency = process.argv[2];
assert.ok(minimum[dependency], `No baseline assertion for ${dependency}`);
const lockfile = JSON.parse(readFileSync(new URL('../frontend/package-lock.json', import.meta.url), 'utf8'));
for (const [path, { version }] of Object.entries(lockfile.packages)) {
    if (!path.endsWith(`node_modules/${dependency}`)) continue;
    const actual = version.split('.').map(Number);
    const bound = minimum[dependency];
    const firstDifference = bound.findIndex((value, index) => value !== actual[index]);
    assert.ok(firstDifference === -1 || actual[firstDifference] > bound[firstDifference], `${dependency} ${version} is below the patched minimum`);
}
