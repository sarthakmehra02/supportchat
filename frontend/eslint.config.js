export default [
    { ignores: ['dist/**', 'node_modules/**'] },
    {
        files: ['src/**/*.{js,jsx}', 'tests/**/*.js', '*.config.js'],
        languageOptions: { parserOptions: { ecmaFeatures: { jsx: true } } },
        rules: {
            'no-debugger': 'error',
            'no-dupe-args': 'error',
            'no-dupe-keys': 'error',
            'no-duplicate-case': 'error',
            'no-invalid-regexp': 'error',
            'no-unreachable': 'error',
            'no-unsafe-finally': 'error',
            'valid-typeof': 'error',
        },
    },
];
