// Cliente del backend (FastAPI). Usa la forma nativa de sus respuestas, sin adaptar.
// Todo error del backend llega como { detalle, pregunta, codigo, id }.

import { anotar, resumir } from './bitacora.js';

// Lo que importa de cada respuesta para entender después qué pasó, sin el resto.
const resumenBorrador = (b) => ({
  id: b.id, estado: b.estado,
  viaje: b.viaje && { origen: b.viaje.origen, paradas: b.viaje.paradas, destino: b.viaje.destino, fecha: b.viaje.fecha, carga: b.viaje.carga_descripcion, peso_t: b.viaje.peso_t, cliente: b.viaje.cliente },
  km: b.ruta?.distancia_km, dias: b.dias_viaje, combustible: b.combustible?.monto, peajes: b.peajes?.monto,
  lineas: Object.fromEntries((b.lineas || []).map((l) => [l.clave, l.monto])),
  costo: b.costo_total, precio: b.precio_cliente, ganancia: b.ganancia_cotizada, avisos: b.avisos, faltantes: b.faltantes,
});
function resumenRespuesta(d) {
  if (!d || typeof d !== 'object') return d;
  if (d.camiones && d.camiones.length) {
    const c = d.camiones.find((x) => x.es_principal) || d.camiones[0];
    return { camion: `${c.marca} ${c.modelo}, ${c.ejes} ejes, ${c.rendimiento_cargado_km_l} km/l`, margen: d.margen_pct, horas: d.horas_manejo_dia,
      reglas: Object.fromEntries(d.reglas.filter((r) => r.monto != null).map((r) => [r.clave, r.monto])) };
  }
  if (d.perfil && d.faltantes) return { camion: resumenRespuesta(d.perfil)?.camion, faltantes: d.faltantes, pregunta: d.pregunta };
  if (d.borrador) return { cambios: d.cambios, aclaracion: d.aclaracion, borrador: resumenBorrador(d.borrador) };
  if (d.precio_cliente !== undefined && d.lineas) return resumenBorrador(d);
  return resumir(d);
}

const BASE = '/api';

export class ApiError extends Error {
  constructor({ status = 0, codigo = 'sin_conexion', detalle = 'No pude conectarme.', pregunta = null } = {}) {
    super(detalle);
    this.status = status;
    this.codigo = codigo;
    this.detalle = detalle;
    this.pregunta = pregunta;
  }
}

async function pedir(metodo, ruta, cuerpo, senal) {
  const esForm = cuerpo instanceof FormData;
  const t0 = performance.now();
  const envio = esForm ? '[audio]' : resumir(cuerpo, 800);
  let r;
  try {
    r = await fetch(BASE + ruta, {
      method: metodo,
      headers: cuerpo && !esForm ? { 'Content-Type': 'application/json' } : undefined,
      body: cuerpo ? (esForm ? cuerpo : JSON.stringify(cuerpo)) : undefined,
      signal: senal,
    });
  } catch (err) {
    anotar('api', { metodo, ruta, envio, estado: 0, ms: Math.round(performance.now() - t0) });
    throw err?.name === 'AbortError' ? new ApiError({ codigo: 'tiempo_agotado', detalle: 'Tardó demasiado.' }) : new ApiError();
  }
  const datos = await r.json().catch(() => null);
  anotar('api', { metodo, ruta, envio, estado: r.status, ms: Math.round(performance.now() - t0), respuesta: resumenRespuesta(datos) });
  if (!r.ok) {
    throw new ApiError({
      status: r.status,
      codigo: datos?.codigo || 'desconocido',
      detalle: typeof datos?.detalle === 'string' ? datos.detalle : 'Algo falló al calcular.',
      pregunta: datos?.pregunta || null,
    });
  }
  return datos;
}

const EXT = { 'audio/webm': 'webm', 'audio/ogg': 'ogg', 'audio/mp4': 'm4a' };

// esperaRespuesta: la IA acaba de preguntar algo, así que «sí» o «dale» solos valen como respuesta.
export function transcribir(audio, esperaRespuesta = false) {
  const tipo = (audio.type || 'audio/webm').split(';')[0];
  const form = new FormData();
  form.append('audio', audio, `frase.${EXT[tipo] || 'webm'}`);
  if (esperaRespuesta) form.append('espera_respuesta', 'true');
  return pedir('POST', '/voz/transcribir', form);
}

// Texto -> URL de un MP3 con la voz de la app. Devuelve null si la voz no está disponible.
export async function hablar(texto, ms = 9000) {
  const corte = new AbortController();
  const reloj = setTimeout(() => corte.abort(), ms);
  try {
    const r = await fetch(BASE + '/voz/hablar', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ texto }), signal: corte.signal,
    });
    if (!r.ok) return null;
    return URL.createObjectURL(await r.blob());
  } catch {
    return null;
  } finally {
    clearTimeout(reloj);
  }
}

export const leerPerfil = () => pedir('GET', '/perfil');
export const guardarPerfil = (perfil) => pedir('PUT', '/perfil', perfil);
export const extraerPerfil = (texto, perfilActual, editando = false) =>
  pedir('POST', '/perfil/extraer', { texto, perfil_actual: perfilActual || null, editando });

export const crearBorrador = (texto) => pedir('POST', '/borradores', { texto });
export const corregir = (id, texto) => pedir('POST', `/borradores/${id}/corregir`, { texto });
export const aceptar = (id) => pedir('POST', `/borradores/${id}/aceptar`);
export const respuestaCliente = (id, acepto) => pedir('POST', `/viajes/${id}/respuesta-cliente`, { acepto });
export const postViaje = (id, texto) => pedir('POST', `/viajes/${id}/post-viaje`, { texto });
export const listarViajes = () => pedir('GET', '/viajes');
export const verViaje = (id) => pedir('GET', `/viajes/${id}`);
export const turno = (cuerpo, senal) => pedir('POST', '/conversacion/turno', cuerpo, senal);
