// Bitácora de la sesión, solo en desarrollo: cada frase, cómo se interpretó, qué respondió el
// backend, qué dijo la IA, los toques y los errores. El servidor de Vite la guarda en
// web/.bitacora/AAAA-MM-DD.jsonl (fuera de git) para revisar después qué se rompió y por qué.

const ACTIVA = import.meta.env.DEV;
const SESION = Math.random().toString(36).slice(2, 8);
let n = 0;

// Sin la geometría de la ruta (pesa mucho y no dice nada) y con tope de largo.
const resumir = (v, max = 2500) => {
  if (v == null) return v;
  const s = JSON.stringify(v, (k, x) => (k === 'geojson' ? '[geojson]' : x));
  return s.length > max ? `${s.slice(0, max)}…` : JSON.parse(s);
};

export function anotar(tipo, datos = {}) {
  if (!ACTIVA) return;
  const linea = JSON.stringify({ t: new Date().toISOString(), sesion: SESION, n: ++n, tipo, ...datos });
  try {
    fetch('/__bitacora', { method: 'POST', body: linea, keepalive: true }).catch(() => {});
  } catch { /* la bitácora nunca rompe la app */ }
}

export { resumir };

if (ACTIVA && typeof window !== 'undefined') {
  anotar('inicio', { pantalla: `${innerWidth}x${innerHeight}`, agente: navigator.userAgent });
  addEventListener('error', (e) => anotar('error_js', { mensaje: e.message, donde: `${e.filename}:${e.lineno}` }));
  addEventListener('unhandledrejection', (e) => anotar('error_js', { mensaje: String(e.reason?.message || e.reason) }));
}
