import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Port 8000 may be occupied by a separate local service. Keep this app's
// development proxy pointed at the ClaimsPro API on its dedicated port.
const backendTarget = process.env.CLAIMSPRO_BACKEND_URL || 'http://127.0.0.1:8001'

export default defineConfig({
    plugins: [react()],
    server: {
        port: 5173,
        host: '127.0.0.1',
        proxy: {
            '/api': {
                target: backendTarget,
                changeOrigin: true,
                secure: false,
            },
            '/seed': {
                target: backendTarget,
                changeOrigin: true,
                secure: false,
            },
            '/ws': {
                target: backendTarget.replace(/^http/, 'ws'),
                ws: true,
            }
        }
    }
})
