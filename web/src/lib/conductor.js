// El conductor de la conversación (POST /conversacion/turno): decide qué hace la app con una frase que
// no es una orden clara, o qué responde. Recibe lo que hay en pantalla y los últimos turnos.
// Si no contesta a tiempo, la app decide sola, como antes del conductor (ver `despachar` en App.jsx).

import * as api from './api.js';
import { focoCamion } from './flota.js';
import { faltantesDe } from './relato.js';

const MAX_TURNOS = 6;
const ESPERA_MS = 3500; // el backend espera al modelo hasta 60 s: aquí se corta antes

let historial = [];

export function recordar(quien, texto) {
  const t = (texto || '').trim();
  if (t) historial = [...historial, { quien, texto: t.slice(0, 400) }].slice(-MAX_TURNOS);
}

// La última frase de la IA, si fue una pregunta.
export function ultimaPregunta() {
  const ia = [...historial].reverse().find((t) => t.quien === 'ia');
  return ia && /\?\s*$/.test(ia.texto) ? ia.texto : null;
}

// Qué respuesta espera la app ahora, si hizo una pregunta.
export function esperaDe(a) {
  if (a.primerUso) return 'perfil';
  if (a.camion) return 'camion';
  if (a.confirmar) return 'confirmar';
  if (a.esperaPrecio) return 'precio_cliente';
  if (a.post && !a.post.cerrado) return 'post_viaje';
  if (a.suscripcion) return 'suscripcion';
  return null;
}

function estadoDe(a, perfil) {
  const b = a.borrador, v = b?.viaje || {}, c = focoCamion(perfil);
  return {
    espera: esperaDe(a),
    propuesta: a.confirmar?.accion || null,
    ultima_pregunta_ia: ultimaPregunta(),
    cotizacion: b ? {
      origen: v.origen || null, destino: v.destino || null, paradas: v.paradas || [],
      precio_cliente: b.precio_cliente, ganancia: b.ganancia_cotizada,
      no_sumados: faltantesDe(b).sinMonto,
      estado: a.respuesta ? 'respondida' : a.aceptado ? 'enviada' : a.asentada ? 'guardada' : 'abierta',
    } : null,
    perfil: c ? { marca: c.marca, modelo: c.modelo, ejes: c.ejes, margen_pct: perfil.margen_pct } : null,
  };
}

export async function decidir(texto, a, perfil) {
  const corte = new AbortController();
  const reloj = setTimeout(() => corte.abort(), ESPERA_MS);
  try {
    // El historial va sin la frase actual: esa va en `texto`.
    const previos = historial.at(-1)?.quien === 'camionero' && historial.at(-1)?.texto === texto.trim() ? historial.slice(0, -1) : historial;
    return await api.turno({ texto, estado: estadoDe(a, perfil), historial: previos }, corte.signal);
  } finally {
    clearTimeout(reloj);
  }
}
