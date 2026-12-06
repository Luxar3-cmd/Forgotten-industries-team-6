// Formato de montos y textos, con la voz de la marca (docs/identidad/README.md).

export function plata(n) {
  if (n === null || n === undefined || Number.isNaN(n)) return '$ —';
  const signo = n < 0 ? '- ' : '';
  return signo + '$ ' + Math.round(Math.abs(n)).toLocaleString('es-CL');
}

export function km(n) {
  return n.toLocaleString('es-CL', { maximumFractionDigits: 1 }) + ' km';
}

export function horas(h) {
  const hh = Math.floor(h);
  const mm = Math.round((h - hh) * 60);
  return mm ? `${hh} h ${mm} min` : `${hh} h`;
}

export function dias(n) {
  return n === 1 ? '1 día' : `${n} días`;
}

// Escapa texto que viene del backend o de la voz antes de ponerlo en el HTML.
export function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

// Nombre de cada costo del borrador, en el orden en que se muestra.
export const COSTOS = [
  ['diesel', 'Diésel'],
  ['peajes', 'Peajes y TAG'],
  ['alojamiento', 'Alojamiento'],
  ['comida', 'Comida'],
  ['mantencion_km', 'Mantención y neumáticos'],
  ['costos_fijos', 'Parte de costos fijos'],
];

// Etiqueta corta del origen de cada valor ("cada valor muestra su origen").
const ORIGENES = {
  tipico: ['típico', 'e'],
  en_vivo: ['en vivo', 's'],
  tabla: ['tabla', 's'],
  calculado: ['calculado', 's'],
  propuesto_ia: ['propuesto', 'e'],
  camionero: ['tuyo', ''],
  margen_camionero: ['tu margen', ''],
};

export function etiquetaOrigen(origen) {
  const [texto, clase] = ORIGENES[origen] || [origen, 's'];
  return `<span class="tg ${clase}">${esc(texto)}</span>`;
}
