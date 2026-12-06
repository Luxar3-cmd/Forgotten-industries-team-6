// Cliente del backend (FastAPI). Usa la forma nativa de sus respuestas, sin adaptar.
// Todo error del backend llega como { detalle, pregunta, codigo, id }.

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

async function pedir(metodo, ruta, cuerpo) {
  const esForm = cuerpo instanceof FormData;
  let r;
  try {
    r = await fetch(BASE + ruta, {
      method: metodo,
      headers: cuerpo && !esForm ? { 'Content-Type': 'application/json' } : undefined,
      body: cuerpo ? (esForm ? cuerpo : JSON.stringify(cuerpo)) : undefined,
    });
  } catch {
    throw new ApiError();
  }
  const datos = await r.json().catch(() => null);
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

export function transcribir(audio) {
  const tipo = (audio.type || 'audio/webm').split(';')[0];
  const form = new FormData();
  form.append('audio', audio, `frase.${EXT[tipo] || 'webm'}`);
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
export const extraerPerfil = (texto, perfilActual) =>
  pedir('POST', '/perfil/extraer', { texto, perfil_actual: perfilActual || null });

export const crearBorrador = (texto) => pedir('POST', '/borradores', { texto });
export const corregir = (id, texto) => pedir('POST', `/borradores/${id}/corregir`, { texto });
export const aceptar = (id) => pedir('POST', `/borradores/${id}/aceptar`);
export const respuestaCliente = (id, acepto) => pedir('POST', `/viajes/${id}/respuesta-cliente`, { acepto });
export const postViaje = (id, texto) => pedir('POST', `/viajes/${id}/post-viaje`, { texto });
export const listarViajes = () => pedir('GET', '/viajes');
export const verViaje = (id) => pedir('GET', `/viajes/${id}`);
