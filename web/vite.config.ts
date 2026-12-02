import react from '@vitejs/plugin-react'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'
import { researchArchive } from './scripts/research-archive.mjs'

export default defineConfig(({ mode }) => ({
  plugins: [react(), researchArchive()],
  publicDir: false,
  envDir: false,
  define: { __LOCAL_MODE__: JSON.stringify(mode === 'full') },
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    cors: false,
    fs: { allow: [
      fileURLToPath(new URL('.', import.meta.url)),
      fileURLToPath(new URL('../src/agentlab/data', import.meta.url)),
    ] },
    proxy: mode === 'full' ? {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: false,
        rewrite: (path) => path.replace(/^\/api(?=\/|$)/, ''),
      },
    } : undefined,
  },
  preview: { host: '127.0.0.1', port: 4173, strictPort: true, cors: false },
}))
