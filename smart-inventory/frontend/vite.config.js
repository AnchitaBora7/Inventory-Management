import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:5000',
      '/reports': 'http://127.0.0.1:5000',
      '/batches': 'http://127.0.0.1:5000',
    },
  },
})
