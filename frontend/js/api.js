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
    // El backend real responde { detalle, pregunta, codigo }; el contrato propuesto decía { error: { codigo, mensaje } }.
    const e = datos.error || {};
    const mensaje = e.mensaje || [datos.detalle, datos.pregunta].filter(Boolean).join(' ') || undefined;
    throw new ApiError({ status: res.status, codigo: e.codigo || datos.codigo, mensaje, campos: datos.campos || e.campos || [] });
  }
  return datos;
}

// ---- Adaptadores: del backend real (backend/app/modulos/cotizador/esquemas.py) a la forma que usan las pantallas ----

const ORIGEN = { dictado: 'camionero' }; // el resto (tipico, en_vivo, tabla, calculado, estimado) se llama igual

function aCarga(v) {
  const peso = v.peso_t ? `${String(v.peso_t).replace('.', ',')} t` : null;
  return [peso, v.carga_descripcion].filter(Boolean).join(', ') || null;
}

function aCostos(b) {
  const costos = {};
  if (b.combustible) {
    const c = b.combustible;
    costos.diesel = { valor: c.monto, origen: ORIGEN[c.origen] || c.origen, fuente: `${Math.round(c.litros)} L a $ ${c.precio_diesel_clp}. ${c.fuente || ''}`.trim() };
  }
  if (b.peajes && b.peajes.detalle.length) {
    const n = b.peajes.detalle.length;
    const estimados = b.peajes.detalle.filter((p) => p.origen === 'estimado').length;
    costos.peajes = { valor: b.peajes.monto, origen: estimados ? 'estimado' : 'tabla', fuente: `${n} ${n === 1 ? 'peaje' : 'peajes'}${estimados ? `, ${estimados} sin tarifa` : ''}` };
  }
  // Las reglas del camionero (viático, mantención, permiso...). Las que no tienen monto no se muestran: van en los avisos.
  (b.lineas || []).filter((l) => l.monto).forEach((l) => {
    costos[l.clave] = { nombre: l.nombre, valor: l.monto, origen: ORIGEN[l.origen] || l.origen, fuente: l.formula };
  });
  return costos;
}

function aBorrador(b) {
  const v = b.viaje || {};
  const r = b.ruta || {};
  return {
    viaje_id: b.id,
    estado: b.estado,
    datos: {
      origen: v.origen,
      destino: v.destino,
      paradas: v.paradas || [],
      carga: aCarga(v),
      cliente: v.cliente,
      incluye_retorno: !!v.incluye_retorno,
      dias_viaje: { valor: b.dias_viaje ?? 1, origen: b.dias_origen === 'dictado' ? 'camionero' : 'propuesto_ia' },
    },
    costos: aCostos(b),
    costo_total: b.costo_total ?? 0,
    precio_cliente: { valor: b.precio_cliente ?? null, origen: b.precio_origen === 'dictado' ? 'camionero' : 'margen_camionero' },
    ganancia: b.ganancia_cotizada ?? b.ganancia_real ?? 0,
    ruta: {
      distancia_km: r.distancia_km || 0,
      duracion_h: r.duracion_h || 0,
      trazado: r.geojson ? r.geojson.geometry : null,
      link_google_maps: r.link_navegacion,
    },
    avisos: b.avisos || [],
  };
}

// 1. Audio → texto
export function transcribir(audioBlob) {
  if (USAR_MOCK) return mock.transcribir(audioBlob);
  const fd = new FormData();
  const tipo = audioBlob.type || '';
  const ext = tipo.includes('ogg') ? 'ogg' : tipo.includes('mp4') ? 'm4a' : 'webm';
  fd.append('audio', audioBlob, `audio.${ext}`);
  return pedir('POST', '/voz/transcribir', fd);
}

// 2. Texto → borrador con la cotización propuesta
export function crearBorrador(texto) {
  if (USAR_MOCK) return mock.crearBorrador(texto);
  return pedir('POST', '/borradores', { texto }).then(aBorrador, (e) => {
    // El backend no dice cuál falta (origen o destino): se piden los dos y la pantalla guarda lo ya dicho.
    if (e.codigo === 'datos_faltantes') { e.codigo = 'faltan_datos'; e.campos = ['origen', 'destino']; }
    throw e;
  });
}

// 3. Corrección dictada → borrador recalculado
export function corregirBorrador(id, texto) {
  if (USAR_MOCK) return mock.corregirBorrador(id, texto);
  return pedir('POST', `/borradores/${id}/corregir`, { texto }).then((r) => {
    // Si el backend necesita aclarar ("¿el precio o el alojamiento?"), no cambió nada: se muestra la pregunta.
    if (r.aclaracion) {
      const opciones = (r.aclaracion.opciones || []).join(' o ');
      throw new ApiError({ status: 422, codigo: 'no_entendi', mensaje: [r.aclaracion.pregunta, opciones].filter(Boolean).join(' ') });
    }
    return aBorrador(r.borrador);
  });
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
  if (USAR_MOCK) return mock.listarViajes();
  return pedir('GET', '/viajes').then((viajes) => viajes
    .filter((v) => v.estado !== 'borrador')
    .map((v) => ({ viaje_id: v.id, origen: v.origen, destino: v.destino, estado: v.estado, precio_cliente: v.precio_cliente, ganancia: v.ganancia_real ?? v.ganancia_cotizada })));
}

// 10. Un viaje
export function obtenerViaje(id) {
  if (USAR_MOCK) return mock.obtenerViaje(id);
  // Un viaje terminado llega como dashboard (post viaje), que todavía no tiene pantalla: se muestra lo que hay.
  return pedir('GET', `/viajes/${id}`).then((v) => aBorrador({ id: Number(id), estado: v.vista === 'dashboard' ? 'terminado' : v.estado, ...v }));
}
