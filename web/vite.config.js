import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { fileURLToPath } from 'node:url';
import { appendFileSync, mkdirSync } from 'node:fs';

// El backend (FastAPI) corre aparte en el 8001. La app lo llama por /api para quedar en un solo
// origen: así el navegador no pide CORS y pasar a HTTPS después es cambiar solo este archivo.
const BACKEND = process.env.FLETEXIBLE_API || 'http://127.0.0.1:8001';

// Bitácora de las pruebas (src/lib/bitacora.js): una línea JSON por evento, un archivo por día.
const DIR_BITACORA = fileURLToPath(new URL('./.bitacora/', import.meta.url));
const bitacora = {
  name: 'bitacora',
  configureServer(server) {
    server.middlewares.use('/__bitacora', (req, res) => {
      let cuerpo = '';
      req.on('data', (c) => { cuerpo += c; });
      req.on('end', () => {
        mkdirSync(DIR_BITACORA, { recursive: true });
        appendFileSync(`${DIR_BITACORA}${new Date().toISOString().slice(0, 10)}.jsonl`, `${cuerpo.replace(/\n/g, ' ')}\n`);
        res.statusCode = 204;
        res.end();
      });
    });
  },
};

export default defineConfig({
  plugins: [react(), tailwindcss(), bitacora],
  resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
  server: {
    port: 5173,
    // El túnel rápido de Cloudflare (cloudflared) entrega una URL *.trycloudflare.com con HTTPS.
    allowedHosts: ['.trycloudflare.com'],
    watch: { ignored: ['**/.bitacora/**'] },
    proxy: { '/api': { target: BACKEND, changeOrigin: true, rewrite: (p) => p.replace(/^\/api/, '') } },
  },
  preview: {
    port: 5173,
    proxy: { '/api': { target: BACKEND, changeOrigin: true, rewrite: (p) => p.replace(/^\/api/, '') } },
  },
});
