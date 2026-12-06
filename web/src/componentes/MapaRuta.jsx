import { useEffect, useMemo, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { km } from '../lib/formato.js';

// Mapa de la ruta sobre OpenStreetMap. Es el componente de frontend/js/mapa.js (mixedpaipo y Pía)
// llevado a React: mismo estilo (línea punteada naranja sobre un trazo oscuro, origen en Papel y
// destino en Cono) y mismo comportamiento: empieza compacto y quieto, y se agranda al tocarlo.

// El servidor público de teselas de OpenStreetMap es para uso moderado
// (https://operations.osmfoundation.org/policies/tiles/); en producción conviene un proveedor propio.
const TESELAS = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
const ATRIBUCION = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';
const COLOR = { cono: '#F28C28', papel: '#F7F6F1', grafito: '#1F2326' };
const GESTOS = ['dragging', 'touchZoom', 'doubleClickZoom', 'boxZoom', 'keyboard'];

// El backend manda un Feature de GeoJSON con un LineString en [lon, lat].
function coordenadasDe(geojson) {
  const g = geojson?.geometry || geojson;
  const c = g?.type === 'LineString' ? g.coordinates : null;
  if (!Array.isArray(c)) return null;
  const buenas = c.filter((p) => Array.isArray(p) && Number.isFinite(p[0]) && Number.isFinite(p[1]));
  return buenas.length >= 2 ? buenas : null;
}

export default function MapaRuta({ geojson, visible, origen, destino, distanciaKm }) {
  const caja = useRef(null);
  const mapa = useRef(null);
  const linea = useRef(null);
  const zoom = useRef(null);
  const [grande, setGrande] = useState(false);
  const coords = useMemo(() => coordenadasDe(geojson), [geojson]);

  const encuadrar = () => {
    if (!mapa.current || !linea.current) return;
    mapa.current.invalidateSize();
    const borde = mapa.current.getContainer().classList.contains('grande') ? 28 : 14;
    mapa.current.fitBounds(linea.current.getBounds(), { padding: [borde, borde] });
  };

  useEffect(() => {
    if (!coords || !caja.current) return undefined;
    const m = L.map(caja.current, {
      zoomControl: false, attributionControl: false, scrollWheelZoom: false,
      ...Object.fromEntries(GESTOS.map((g) => [g, false])),
    });
    L.control.attribution({ prefix: false }).addTo(m);
    L.tileLayer(TESELAS, { attribution: ATRIBUCION, maxZoom: 19 }).addTo(m);
    const puntos = coords.map(([lon, lat]) => [lat, lon]); // GeoJSON es [lon, lat]; Leaflet, [lat, lon]
    const trazo = { lineCap: 'round', lineJoin: 'round', interactive: false };
    L.polyline(puntos, { ...trazo, color: COLOR.grafito, opacity: 0.7, weight: 7 }).addTo(m);
    linea.current = L.polyline(puntos, { ...trazo, color: COLOR.cono, opacity: 1, weight: 4.5, dashArray: '0.1 9' }).addTo(m);
    const punto = (ll, relleno) => L.circleMarker(ll, { radius: 8, color: COLOR.grafito, weight: 2.5, fillColor: relleno, fillOpacity: 1, interactive: false }).addTo(m);
    punto(puntos[0], COLOR.papel);
    punto(puntos[puntos.length - 1], COLOR.cono);
    m.on('click', () => setGrande(true));
    mapa.current = m;
    encuadrar();
    return () => { m.remove(); mapa.current = linea.current = zoom.current = null; };
  }, [coords]);

  // Compacto es una vista previa quieta; grande se puede mover y acercar.
  useEffect(() => {
    const m = mapa.current;
    if (!m) return undefined;
    GESTOS.forEach((g) => m[g][grande ? 'enable' : 'disable']());
    if (grande && !zoom.current) zoom.current = L.control.zoom({ position: 'topleft', zoomInTitle: 'Acercar', zoomOutTitle: 'Alejar' }).addTo(m);
    if (!grande && zoom.current) { zoom.current.remove(); zoom.current = null; }
    // La caja cambia de alto con una transición (al aparecer la fila y al agrandarse): se encuadra al final.
    const ids = [60, 420, 700].map((ms) => setTimeout(encuadrar, ms));
    return () => ids.forEach(clearTimeout);
  }, [grande, visible, coords]);

  if (!coords) return <p className="mapa-sin">No tengo el trazado de esta ruta.</p>;

  return (
    <div className="mapa-caja">
      <div
        ref={caja} className={`mapa ${grande ? 'grande' : 'compacto'}`} role="group"
        aria-label={`Mapa de la ruta de ${origen || 'origen'} a ${destino || 'destino'}, ${km(distanciaKm)}`}
      />
      <button
        className="mapa-boton" type="button" aria-expanded={grande}
        aria-label={grande ? 'Reducir el mapa' : 'Ver la ruta en el mapa grande'} onClick={() => setGrande((g) => !g)}
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          {grande
            ? <path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5" />
            : <path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5" />}
        </svg>
      </button>
    </div>
  );
}
