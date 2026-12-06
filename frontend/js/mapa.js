// Mapa de la ruta (componente de Pía). Dibuja el GeoJSON que manda el backend (`ruta.trazado`,
// un LineString con [lon, lat]) sobre Leaflet. El estilo sale de la maqueta: línea punteada
// naranja sobre un trazo claro, origen en Papel y destino en Cono.
// Leaflet se carga la primera vez que se necesita. Si no carga (sin señal), se dibuja la línea
// sola en SVG para que la pantalla no quede vacía.
import { TILES_URL, TILES_ATRIBUCION } from './config.js';
import { km } from './formato.js';

const LEAFLET = {
  js: 'https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.js',
  jsSri: 'sha384-cxOPjt7s7Iz04uaHJceBmS+qpjv2JkIHNVcuOrM+YHwZOmJGBXI00mdUXEq65HTH',
  css: 'https://cdn.jsdelivr.net/npm/leaflet@1.9.4/dist/leaflet.css',
  cssSri: 'sha384-sHL9NAb7lN7rfvG5lfHpm643Xkcjzp4jFvuavGOndn6pjVqS6ny56CAt3nsEVT4H',
};

const COLOR = { cono: '#F28C28', papel: '#F7F6F1', grafito: '#1F2326' };

const INTERACCION_OFF = { dragging: false, touchZoom: false, doubleClickZoom: false, boxZoom: false, keyboard: false };

let cargando = null;
let actual = null; // el mapa de Leaflet que está en pantalla

function cargarLeaflet() {
  if (window.L) return Promise.resolve(window.L);
  if (cargando) return cargando;
  cargando = new Promise((resolver, rechazar) => {
    const css = document.createElement('link');
    Object.assign(css, { rel: 'stylesheet', href: LEAFLET.css, integrity: LEAFLET.cssSri, crossOrigin: '' });
    document.head.append(css);
    const js = document.createElement('script');
    Object.assign(js, { src: LEAFLET.js, integrity: LEAFLET.jsSri, crossOrigin: '' });
    js.onload = () => resolver(window.L);
    js.onerror = () => { cargando = null; rechazar(new Error('No cargó Leaflet')); };
    document.head.append(js);
  });
  return cargando;
}

/** Quita el mapa de la pantalla anterior. Hay que llamarlo antes de reemplazar el HTML. */
export function desmontar() {
  if (actual) { actual.remove(); actual = null; }
}

// Un trazado sirve si es un LineString con al menos dos puntos [lon, lat] válidos.
function coordenadasDe(trazado) {
  const c = trazado && trazado.type === 'LineString' ? trazado.coordinates : null;
  if (!Array.isArray(c) || c.length < 2) return null;
  const buenas = c.filter((p) => Array.isArray(p) && Number.isFinite(p[0]) && Number.isFinite(p[1]));
  return buenas.length >= 2 ? buenas : null;
}

function vacio(contenedor, icono, texto) {
  contenedor.classList.add('mapa-vacio');
  contenedor.innerHTML = `<i class="ti ti-${icono}" aria-hidden="true"></i><span>${texto}</span>`;
}

// Línea sola en SVG, sin fondo. Se proyecta con la latitud media para que no se vea aplastada.
function dibujarSvg(contenedor, coords) {
  const lat0 = coords.reduce((s, p) => s + p[1], 0) / coords.length;
  const ex = Math.cos((lat0 * Math.PI) / 180);
  const pts = coords.map(([lon, lat]) => [lon * ex, -lat]);
  const xs = pts.map((p) => p[0]);
  const ys = pts.map((p) => p[1]);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const ancho = Math.max(x1 - x0, 1e-6);
  const alto = Math.max(y1 - y0, 1e-6);
  const W = 320, H = 200, M = 22;
  const esc = Math.min((W - 2 * M) / ancho, (H - 2 * M) / alto);
  const ox = (W - ancho * esc) / 2;
  const oy = (H - alto * esc) / 2;
  const xy = pts.map(([x, y]) => [ox + (x - x0) * esc, oy + (y - y0) * esc]);
  const d = xy.map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`).join('');
  const [a, b] = [xy[0], xy[xy.length - 1]];
  contenedor.classList.add('mapa-svg');
  contenedor.innerHTML = `<svg viewBox="0 0 ${W} ${H}" aria-hidden="true">
    <path d="${d}" fill="none" stroke="rgba(247,246,241,0.28)" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
    <path d="${d}" fill="none" stroke="${COLOR.cono}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="0.1 6"/>
    <circle cx="${a[0].toFixed(1)}" cy="${a[1].toFixed(1)}" r="7" fill="${COLOR.papel}"/><circle cx="${a[0].toFixed(1)}" cy="${a[1].toFixed(1)}" r="2.8" fill="${COLOR.grafito}"/>
    <circle cx="${b[0].toFixed(1)}" cy="${b[1].toFixed(1)}" r="7" fill="${COLOR.cono}"/><circle cx="${b[0].toFixed(1)}" cy="${b[1].toFixed(1)}" r="2.8" fill="${COLOR.grafito}"/>
  </svg>
  <span class="mapa-nota">Sin fondo de mapa: no hay señal para cargarlo.</span>`;
}

/**
 * Dibuja la ruta en `contenedor`.
 * @param {HTMLElement} contenedor
 * @param {{trazado?: object, distancia_km?: number}} ruta  `ruta` del borrador
 * @param {{origen: string, destino: string}} lugares  para el texto accesible
 * @param {{ejemplo?: boolean, boton?: HTMLElement}} opciones  `ejemplo`: son datos de mock, el aviso lo dice;
 *   `boton`: el botón que agranda y reduce el mapa
 */
export async function montar(contenedor, ruta, lugares, opciones = {}) {
  desmontar();
  if (opciones.boton) opciones.boton.hidden = true; // solo se muestra cuando hay un mapa que agrandar
  const coords = coordenadasDe(ruta && ruta.trazado);
  if (!coords) {
    vacio(contenedor, 'route-off', opciones.ejemplo
      ? 'Este viaje de ejemplo no trae trazado. Prueba con La Serena, Valparaíso, San Antonio, Talca, Concepción o Temuco.'
      : 'No tengo el trazado de esta ruta. Puedes verla en Google Maps.');
    return;
  }

  contenedor.setAttribute('role', 'group'); // no "img": taparía los botones de zoom a los lectores de pantalla
  contenedor.setAttribute('aria-label', `Mapa de la ruta de ${lugares.origen} a ${lugares.destino}, ${km(ruta.distancia_km || 0)}`);
  contenedor.classList.add('mapa-cargando');

  let L;
  try {
    L = await cargarLeaflet();
  } catch {
    // Puede que la pantalla ya haya cambiado mientras cargaba.
    if (contenedor.isConnected) { contenedor.classList.remove('mapa-cargando'); dibujarSvg(contenedor, coords); }
    return;
  }
  if (!contenedor.isConnected) return; // el usuario se fue de la pantalla antes de que cargara

  contenedor.classList.remove('mapa-cargando');
  // Empieza compacto y quieto: es una vista previa (como en docs/ux). Tocarlo, o el botón, lo abre grande.
  const mapa = L.map(contenedor, { zoomControl: false, attributionControl: false, scrollWheelZoom: false, ...INTERACCION_OFF });
  actual = mapa;
  L.control.attribution({ prefix: false }).addTo(mapa);

  L.tileLayer(TILES_URL, { attribution: TILES_ATRIBUCION, maxZoom: 19 }).addTo(mapa);

  const latlngs = coords.map(([lon, lat]) => [lat, lon]); // GeoJSON es [lon, lat]; Leaflet, [lat, lon]
  const trazo = { lineCap: 'round', lineJoin: 'round', interactive: false };
  L.polyline(latlngs, { ...trazo, color: COLOR.grafito, opacity: 0.7, weight: 7 }).addTo(mapa);
  const linea = L.polyline(latlngs, { ...trazo, color: COLOR.cono, opacity: 1, weight: 4.5, dashArray: '0.1 9' }).addTo(mapa);

  const punto = (ll, relleno) => L.circleMarker(ll, { radius: 8, color: COLOR.grafito, weight: 2.5, fillColor: relleno, fillOpacity: 1, interactive: false }).addTo(mapa);
  punto(latlngs[0], COLOR.papel);
  punto(latlngs[latlngs.length - 1], COLOR.cono);

  const encuadrar = () => { mapa.invalidateSize(); mapa.fitBounds(linea.getBounds(), { padding: [24, 24] }); };
  let zoom = null;
  const boton = opciones.boton;

  function fijarTamano(grande) {
    contenedor.classList.toggle('grande', grande);
    contenedor.classList.toggle('compacto', !grande);
    for (const h of ['dragging', 'touchZoom', 'doubleClickZoom', 'boxZoom', 'keyboard']) mapa[h][grande ? 'enable' : 'disable']();
    if (grande && !zoom) zoom = L.control.zoom({ position: 'topleft', zoomInTitle: 'Acercar', zoomOutTitle: 'Alejar' }).addTo(mapa);
    if (!grande && zoom) { zoom.remove(); zoom = null; }
    if (boton) {
      boton.setAttribute('aria-expanded', String(grande));
      boton.setAttribute('aria-label', grande ? 'Reducir el mapa' : 'Ver la ruta en el mapa grande');
      boton.innerHTML = `<i class="ti ti-arrows-${grande ? 'minimize' : 'maximize'}" aria-hidden="true"></i>`;
    }
    encuadrar();
  }

  fijarTamano(false);
  if (boton) {
    boton.hidden = false;
    boton.onclick = () => fijarTamano(!contenedor.classList.contains('grande'));
  }
  mapa.on('click', () => { if (!contenedor.classList.contains('grande')) fijarTamano(true); });
  // Si el contenedor cambió de tamaño al pintarse, Leaflet necesita recalcularlo.
  requestAnimationFrame(() => { if (actual === mapa) encuadrar(); });
}
