import { cpSync } from 'node:fs'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// WHY: pdf.js needs these for CJK text, some image formats and non-embedded fonts.
// Serving our own copy (not a CDN) keeps the viewer working without internet.
for (const dir of ['cmaps', 'wasm', 'standard_fonts']) {
  cpSync(`node_modules/pdfjs-dist/${dir}`, `public/pdfjs/${dir}`, { recursive: true })
}

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    // 127.0.0.1, not localhost: Node may resolve localhost to IPv6, where uvicorn is not listening.
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
})
