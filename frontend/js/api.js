// Capa de API del frontend. Es el único archivo que conoce el contrato
// (docs/pivotes/2026-12-06-0220-luxar3-cmd-contrato-api-borradores.md).
// Con USAR_MOCK usa mocks.js, que devuelve las mismas formas que el backend.
import { USAR_MOCK, API_URL } from './config.js';
import * as mock from './mocks.js';
import { ApiError } from './errores.js';

export { ApiError };

async function pedir(metodo, ruta, cuerpo) {
  const opciones = { method: metodo, headers: {} };
  if (cuerpo instanceof FormData) {
    opciones.body = cuerpo;
  } else if (cuerpo !== undefined) {
    opciones.headers['Content-Type'] = 'application/json';
    opciones.body = JSON.stringify(cuerpo);
  }
  let res;
  try {
    res = await fetch(API_URL + ruta, opciones);
  } catch {
    throw new ApiError({ codigo: 'sin_conexion', mensaje: 'No hay conexión con el servidor.' });
  }
  const datos = await res.json().catch(() => ({}));
  if (!res.ok) {
    const e = datos.error || {};
    throw new ApiError({ status: res.status, codigo: e.codigo, mensaje: e.mensaje, campos: datos.campos || e.campos || [] });
  }
  return datos;
}

// 1. Audio → texto
export function transcribir(audioBlob) {
  if (USAR_MOCK) return mock.transcribir(audioBlob);
  const fd = new FormData();
  const ext = (audioBlob.type || '').includes('ogg') ? 'ogg' : 'webm';
  fd.append('audio', audioBlob, `audio.${ext}`);
  return pedir('POST', '/voz/transcribir', fd);
}

// 2. Texto → borrador con la cotización propuesta
export function crearBorrador(texto) {
  return USAR_MOCK ? mock.crearBorrador(texto) : pedir('POST', '/borradores', { texto });
}

// 3. Corrección dictada → borrador recalculado
export function corregirBorrador(id, texto) {
  return USAR_MOCK ? mock.corregirBorrador(id, texto) : pedir('POST', `/borradores/${id}/corregir`, { texto });
}

// 4. Aceptar → mensaje para el cliente
export function aceptarBorrador(id) {
  return USAR_MOCK ? mock.aceptarBorrador(id) : pedir('POST', `/borradores/${id}/aceptar`);
}

// 5. Respuesta del cliente
export function respuestaCliente(id, acepto) {
  return USAR_MOCK ? mock.respuestaCliente(id, acepto) : pedir('POST', `/viajes/${id}/respuesta-cliente`, { acepto });
}

// 9. Historial
export function listarViajes() {
  return USAR_MOCK ? mock.listarViajes() : pedir('GET', '/viajes');
}

// 10. Un viaje
export function obtenerViaje(id) {
  return USAR_MOCK ? mock.obtenerViaje(id) : pedir('GET', `/viajes/${id}`);
}
