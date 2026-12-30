import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: { rollupOptions: { input: ['index.html', 'new.html'] } },
  server: {
    port: 3000,
    proxy: {
      // the change search service, for new.html
      '^/(changes|near|find|old|me|allow)\\b': 'http://localhost:8090',
      '/api': {
        target: 'http://localhost:8080',
        changeOrigin: true,
      },
      '/tiles': {
        target: 'http://localhost:8080',
        changeOrigin: true,
      },
    },
  },
})
