import { svelte } from '@sveltejs/vite-plugin-svelte'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [svelte()],
  optimizeDeps: { exclude: ['maplibre-gl'] }, // its module worker is found next to the file; pre-bundling breaks that path
  server: { port: 5180, proxy: { '/api': 'http://127.0.0.1:8600' } },
  build: { target: 'es2022', chunkSizeWarningLimit: 1200 },
})
