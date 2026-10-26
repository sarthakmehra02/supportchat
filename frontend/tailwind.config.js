/** @type {import('tailwindcss').Config} */
export default {
    content: [
        "./index.html",
        "./src/**/*.{js,ts,jsx,tsx}",
    ],
    theme: {
        extend: {
            colors: {
                ink: '#1C2321',
                paper: '#F7F5F0',
                surface: '#FFFFFF',
                slate: {
                    DEFAULT: '#5B6563',
                    muted: '#5B6563',
                    subtle: 'rgba(91, 101, 99, 0.12)',
                    border: 'rgba(91, 101, 99, 0.20)',
                    hover: 'rgba(91, 101, 99, 0.06)',
                },
                'verify-teal': {
                    DEFAULT: '#1F6F64',
                    hover: '#195950',
                    light: 'rgba(31, 111, 100, 0.08)',
                    border: 'rgba(31, 111, 100, 0.25)',
                },
                'claim-rust': {
                    DEFAULT: '#A8491F',
                    hover: '#8C3D19',
                    light: 'rgba(168, 73, 31, 0.08)',
                    border: 'rgba(168, 73, 31, 0.25)',
                },
                'agent-blue': {
                    DEFAULT: '#3A4F66',
                    hover: '#2D3E50',
                    light: 'rgba(58, 79, 102, 0.08)',
                    border: 'rgba(58, 79, 102, 0.25)',
                },
                status: {
                    approved: '#1F6F64',
                    review: '#B8860B',
                    rejected: '#8B3A3A',
                    draft: '#8A8578',
                }
            },
            fontFamily: {
                serif: ['Fraunces', 'Georgia', 'serif'],
                sans: ['Inter', '-apple-system', 'BlinkMacSystemFont', 'sans-serif'],
                mono: ['"IBM Plex Mono"', 'Menlo', 'monospace'],
            },
            borderRadius: {
                DEFAULT: '6px',
                sm: '4px',
                md: '6px',
                lg: '8px',
            }
        },
    },
    plugins: [],
}
