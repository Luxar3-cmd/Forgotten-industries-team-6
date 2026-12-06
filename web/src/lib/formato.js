// Formato de montos, fechas y distancias. Todos los montos son pesos chilenos enteros.

export const plata = (n) => (n < 0 ? '−' : '') + '$' + Math.abs(Math.round(n || 0)).toLocaleString('es-CL');
// Con signo siempre: la ganancia y la pérdida no dependen solo del color.
export const conSigno = (n) => (n < 0 ? '−' : '+') + '$' + Math.abs(Math.round(n || 0)).toLocaleString('es-CL');

export const km = (n) => `${Math.round(n || 0).toLocaleString('es-CL')} km`;
export const dias = (n) => `${n} día${n === 1 ? '' : 's'}`;
export const noches = (n) => `${n} noche${n === 1 ? '' : 's'}`;
// El backend guarda el margen como fracción (0.3 = 30 %).
// El backend entrega el margen como fracción (0,3 = 30 %), también cuando pasa del 100 %.
export const pct = (v) => `${Math.round(v * 1000) / 10} %`.replace('.', ',');

const DIAS = ['Dom', 'Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb'];
const MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
// '2026-12-06' -> 'Dom 6 dic'. Se arma a mano para no depender de la zona horaria del navegador.
export function fechaCorta(iso) {
  if (!iso) return null;
  const [a, m, d] = iso.split('-').map(Number);
  const f = new Date(a, m - 1, d);
  return `${DIAS[f.getDay()]} ${d} ${MESES[m - 1]}`;
}

const DIAS_LARGOS = ['domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado'];
const MESES_LARGOS = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
// '2026-12-07' -> 'lunes 7 de diciembre', para decirla en voz alta.
export function fechaLarga(iso) {
  if (!iso) return null;
  const [a, m, d] = iso.split('-').map(Number);
  return `${DIAS_LARGOS[new Date(a, m - 1, d).getDay()]} ${d} de ${MESES_LARGOS[m - 1]}`;
}

// Lugares del viaje en orden, sin repetir vecinos (el backend a veces repite el destino como parada).
export function paradasDe(viaje) {
  const todas = [viaje?.origen, ...(viaje?.paradas || []), viaje?.destino].filter(Boolean);
  return todas.filter((p, i) => i === 0 || p.toLowerCase() !== todas[i - 1].toLowerCase());
}

// Para la voz del navegador: '$214.000' -> '214 mil pesos'. La voz del backend ya lo hace sola.
export function paraVoz(texto) {
  return texto.replace(/([+−-]?)\$\s?([\d.]+)/g, (_, signo, num) => {
    const n = Number(num.replace(/\./g, ''));
    const millones = Math.floor(n / 1e6), miles = Math.floor((n % 1e6) / 1000), resto = n % 1000;
    const partes = [];
    if (millones) partes.push(millones === 1 ? 'un millón' : `${millones} millones`);
    if (miles) partes.push(`${miles} mil`);
    if (resto || !partes.length) partes.push(String(resto));
    return `${signo === '−' || signo === '-' ? 'menos ' : ''}${partes.join(' ')} pesos`;
  }).replace(/→/g, 'a').replace(/km\b/g, 'kilómetros');
}
