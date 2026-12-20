import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const proxyTarget =
    process.env.VITE_API_PROXY_TARGET ||
    env.VITE_API_PROXY_TARGET ||
    'http://localhost:8000'
  // Dev-сервер слушает только localhost, чтобы не оказаться в сети/интернете.
  const devHost = process.env.VITE_DEV_HOST || env.VITE_DEV_HOST || '127.0.0.1'

  return {
    plugins: [react()],
    server: {
      host: devHost,
      port: 5173,
      strictPort: true,
      proxy: {
        '/analyze-site': {
          target: proxyTarget,
          changeOrigin: true,
        },
      },
    },
  }
})
