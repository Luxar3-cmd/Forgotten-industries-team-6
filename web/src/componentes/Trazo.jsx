import { useMemo } from 'react';

const ANCHO = 300, ALTO = 72, MARGEN = 14, MEDIO = ALTO / 2, ALTO_UTIL = 22;

// Convierte la geometría real de la ruta (GeoJSON, [lon, lat]) en el trazo del diseño: el origen
// queda a la izquierda, el destino a la derecha, y las curvas son las del camino real.
function camino(geojson) {
  const coords = geojson?.geometry?.coordinates || geojson?.coordinates;
  if (!Array.isArray(coords) || coords.length < 2) return null;
  const salto = Math.max(1, Math.floor(coords.length / 90));
  const pts = coords.filter((_, i) => i % salto === 0 || i === coords.length - 1);
  const [x0, y0] = pts[0];
  const [x1, y1] = pts[pts.length - 1];
  const cosLat = Math.cos((y0 * Math.PI) / 180); // un grado de longitud mide menos lejos del ecuador
  let ux = (x1 - x0) * cosLat, uy = y1 - y0;
  const largo = Math.hypot(ux, uy);
  if (!largo) return null;
  ux /= largo; uy /= largo;
  const girados = pts.map(([x, y]) => {
    const dx = (x - x0) * cosLat, dy = y - y0;
    return [dx * ux + dy * uy, dx * uy - dy * ux]; // a lo largo del viaje, y hacia el costado
  });
  const min = Math.min(...girados.map((p) => p[0])), max = Math.max(...girados.map((p) => p[0]));
  const lado = Math.max(...girados.map((p) => Math.abs(p[1]))) || 1;
  const ex = (ANCHO - 2 * MARGEN) / (max - min || 1);
  const ey = Math.min(ex, ALTO_UTIL / lado);
  const xy = girados.map(([a, b]) => [MARGEN + (a - min) * ex, MEDIO + b * ey]);
  return {
    d: 'M' + xy.map(([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`).join(' L'),
    inicio: xy[0],
    fin: xy[xy.length - 1],
  };
}

const RESPALDO = { d: 'M14 58 C 70 54, 96 22, 150 30 S 240 12, 286 14', inicio: [14, 58], fin: [286, 14] };

export default function Trazo({ geojson, dibujado }) {
  const c = useMemo(() => camino(geojson) || RESPALDO, [geojson]);
  return (
    <svg className={`map${dibujado ? ' drawn' : ''}`} viewBox={`0 0 ${ANCHO} ${ALTO}`} preserveAspectRatio="none" aria-hidden="true">
      <path className="rt" pathLength="1" d={c.d} fill="none" style={{ stroke: 'var(--rt)' }} strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
      <circle className="c1" cx={c.inicio[0]} cy={c.inicio[1]} r="6" style={{ fill: 'var(--stop-fill)', stroke: 'var(--stop)' }} strokeWidth="3" />
      <circle className="c3" cx={c.fin[0]} cy={c.fin[1]} r="7" style={{ fill: 'var(--dest)' }} />
    </svg>
  );
}
