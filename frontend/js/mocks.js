// Backend de mentira para avanzar sin esperar al real.
// Devuelve exactamente las formas del contrato. Los montos son de ejemplo:
// el cálculo de verdad es de Pepe (backend) y los datos en vivo, de Pía (spikes/).
import { ApiError } from './errores.js';
import { TRAZADOS } from './trazados.js';

const espera = (ms) => new Promise((r) => setTimeout(r, ms));

// Perfil de ejemplo (supuestos, no datos de un camionero real).
const PERFIL = {
  margen_pct: 0.35,
  alojamiento_dia: 50000, // de la llamada con el camionero
  comida_dia: 15000,
  horas_manejo_dia: 9,
  ejes: 3,
  rendimiento_km_l: 3.5,
  costo_mantencion: 900000,
  km_entre_mantenciones: 20000,
  costo_neumaticos: 2400000,
  vida_util_neumaticos_km: 100000,
  costos_fijos_mes_clp: 600000,
};
const PRECIO_DIESEL = 1150; // ejemplo; el real sale de la CNE

// Distancias de ejemplo desde Santiago (Santiago–La Serena sale de los spikes del repo).
const RUTAS = {
  'la serena': [472.6, 5.88],
  'valparaiso': [116, 1.6],
  'viña del mar': [124, 1.7],
  'quintero': [155, 2.1],
  'papudo': [170, 2.4],
  'san antonio': [113, 1.5],
  'rancagua': [87, 1.1],
  'talca': [255, 3.0],
  'chillan': [400, 4.6],
  'concepcion': [500, 5.8],
  'temuco': [680, 7.8],
  'puerto montt': [1030, 11.8],
  'copiapo': [800, 9.4],
  'antofagasta': [1360, 15.8],
  'calama': [1560, 18.2],
  'arica': [2060, 24.5],
};

const sinTilde = (s) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();
const capital = (s) => s.trim().replace(/\s+/g, ' ').replace(/(^|\s)\S/g, (c) => c.toUpperCase());

function leerMonto(t) {
  // "900 lucas", "900 mil", "$900.000", "900000"
  const m = t.match(/(\d[\d.]*)\s*(lucas|luca|mil|k)\b/i) || t.match(/\$\s*(\d[\d.]*)/) || t.match(/\b(\d{5,})\b/);
  if (!m) return null;
  let n = Number(m[1].replace(/\./g, ''));
  if (m[2]) n *= 1000;
  return n;
}

function extraerViaje(texto) {
  const t = ' ' + texto + ' ';
  const ruta = t.match(/\bde(?:sde)?\s+([a-záéíóúñ\s]+?)\s+(?:a|hasta|hacia)\s+([a-záéíóúñ\s]+?)(?=[,.;]|\s+(?:pasando|con|el|la|los|para|cliente|y|son|lleva|llevo)\b|\s*$)/i);
  const paradas = [...t.matchAll(/pasando\s+por\s+([a-záéíóúñ\s]+?)(?=[,.;]|\s+(?:y|con|el|cliente)\b|\s*$)/gi)].map((m) => capital(m[1]));
  const carga = t.match(/(\d+[.,]?\d*)\s*(toneladas|tonelada|ton|t|kilos|kg)\b/i);
  const cliente = t.match(/cliente\s+(?:es\s+)?([a-záéíóúñ]+)/i);
  const fin = '(?=[,.;]|\\s+(?:pasando|con|el|la|los|para|cliente|y|son|lleva|llevo)\\b|\\s*$)';
  const soloOrigen = ruta ? null : t.match(new RegExp('\\bde(?:sde)?\\s+([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)?)' + fin));
  const soloDestino = ruta ? null : t.match(new RegExp('\\b(?:a|hasta|hacia)\\s+([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)?)' + fin));
  return {
    origen: ruta ? capital(ruta[1]) : soloOrigen ? capital(soloOrigen[1]) : null,
    destino: ruta ? capital(ruta[2]) : soloDestino ? capital(soloDestino[1]) : null,
    paradas,
    carga: carga ? `${carga[1].replace('.', ',')} ${/kil|kg/i.test(carga[2]) ? 'kg' : 't'}` : null,
    cliente: cliente ? capital(cliente[1]) : null,
    incluye_retorno: !/solo\s+ida|sin\s+vuelta/i.test(t),
  };
}

// Para los destinos sin trazado real guardado, la ruta viene sin geometría (como si ORS no la hubiera dado).
function trazadoDe(clave) {
  const coordinates = TRAZADOS[clave];
  return coordinates ? { type: 'LineString', coordinates } : null;
}

function rutaDe(datos) {
  const clave = sinTilde(datos.destino || '');
  const [dist, dur] = RUTAS[clave] || [300, 3.6];
  const puntos = [datos.origen, ...datos.paradas, datos.destino].map((p) => encodeURIComponent(p + ', Chile'));
  const link = 'https://www.google.com/maps/dir/' + puntos.join('/');
  return { distancia_km: dist, duracion_h: dur, trazado: trazadoDe(clave), link_google_maps: link };
}

function calcular(v) {
  const vueltas = v.datos.incluye_retorno ? 2 : 1;
  const kmTotal = v.ruta.distancia_km * vueltas;
  if (v.datos.dias_viaje.origen !== 'camionero') {
    v.datos.dias_viaje = { valor: Math.max(1, Math.ceil((v.ruta.duracion_h * vueltas) / PERFIL.horas_manejo_dia)), origen: 'propuesto_ia' };
  }
  const d = v.datos.dias_viaje.valor;
  const porKm = PERFIL.costo_mantencion / PERFIL.km_entre_mantenciones + PERFIL.costo_neumaticos / PERFIL.vida_util_neumaticos_km;
  const r = (n) => Math.round(n / 100) * 100;
  v.costos = {
    diesel: { valor: r((kmTotal / PERFIL.rendimiento_km_l) * PRECIO_DIESEL), origen: 'en_vivo', fuente: 'CNE (ejemplo)' },
    peajes: { valor: r(v.ruta.distancia_km * 45 * vueltas), origen: 'tabla', fuente: `Tarifas MOP 2026, ${PERFIL.ejes} ejes (ejemplo)` },
    alojamiento: { valor: v.alojamiento_dia * Math.max(0, d - 1), origen: v.alojamiento_origen, fuente: d - 1 === 1 ? '1 noche' : `${d - 1} noches` },
    comida: { valor: PERFIL.comida_dia * d, origen: 'tipico', fuente: `${d} días, valor típico` },
    mantencion_km: { valor: r(kmTotal * porKm), origen: 'calculado', fuente: `${Math.round(kmTotal)} km × $ ${Math.round(porKm)}` },
    costos_fijos: { valor: r((PERFIL.costos_fijos_mes_clp / 30) * d), origen: 'calculado', fuente: `${d} días del mes` },
  };
  v.costo_total = Object.values(v.costos).reduce((s, c) => s + c.valor, 0);
  if (v.precio_cliente.origen !== 'camionero') {
    v.precio_cliente = { valor: Math.round((v.costo_total * (1 + PERFIL.margen_pct)) / 1000) * 1000, origen: 'margen_camionero' };
  }
  v.ganancia = v.precio_cliente.valor - v.costo_total;
  v.avisos = [];
  if (v.costos.diesel.fuente.includes('ejemplo')) v.avisos.push('Datos de ejemplo: el backend real todavía no está conectado.');
  if (v.ganancia < 0) v.avisos.push('Con ese precio pierdes plata en este viaje.');
  return v;
}

let siguienteId = 13;
const VIAJES = new Map();

function vista(v) {
  // Lo que devuelve el backend (sin los campos internos del mock).
  const { alojamiento_dia, alojamiento_origen, creado, ejemplo, ...publico } = v;
  return structuredClone(publico);
}

function nuevoViaje(datos, estado = 'borrador') {
  const v = {
    viaje_id: siguienteId++,
    estado,
    datos: { ...datos, dias_viaje: { valor: 1, origen: 'propuesto_ia' } },
    costos: {},
    costo_total: 0,
    precio_cliente: { valor: 0, origen: 'margen_camionero' },
    ganancia: 0,
    ruta: rutaDe(datos),
    avisos: [],
    alojamiento_dia: PERFIL.alojamiento_dia,
    alojamiento_origen: 'camionero',
    creado: new Date(),
  };
  calcular(v);
  VIAJES.set(v.viaje_id, v);
  return v;
}

// Historial de ejemplo
nuevoViaje({ origen: 'Santiago', destino: 'Talca', paradas: [], carga: '8 t', cliente: 'Ferretería Sur', incluye_retorno: true }, 'cliente_acepto').ejemplo = true;
nuevoViaje({ origen: 'Santiago', destino: 'Valparaíso', paradas: [], carga: '5 t', cliente: 'Pedro', incluye_retorno: true }, 'aceptado').ejemplo = true;

function buscar(id) {
  const v = VIAJES.get(Number(id));
  if (!v) throw new ApiError({ status: 404, codigo: 'no_existe', mensaje: 'Ese viaje no existe.' });
  return v;
}

const EJEMPLOS = [
  'Flete de Santiago a La Serena, 3 toneladas, cliente Juan',
  'Tengo que llevar 10 toneladas de Santiago a Papudo pasando por Quintero, cliente Rosa',
  'De Santiago a Temuco, 12 toneladas de carga seca, cliente Agrícola Andes',
];
let ejemplo = 0;

// ---- Endpoints ----

export async function transcribir() {
  await espera(900);
  return { texto: EJEMPLOS[ejemplo++ % EJEMPLOS.length] };
}

export async function crearBorrador(texto) {
  await espera(1200);
  const datos = extraerViaje(texto);
  const faltan = ['origen', 'destino'].filter((k) => !datos[k]);
  if (faltan.length) {
    throw new ApiError({ status: 422, codigo: 'faltan_datos', mensaje: `Me falta el ${faltan.join(' y el ')}.`, campos: faltan });
  }
  return vista(nuevoViaje(datos));
}

export async function corregirBorrador(id, texto) {
  await espera(1000);
  const v = buscar(id);
  if (v.estado !== 'borrador') throw new ApiError({ status: 400, codigo: 'no_es_borrador', mensaje: 'Este viaje ya se aceptó.' });
  const t = texto.toLowerCase();
  let entendi = false;

  const d = t.match(/(\d+)\s*d[ií]as?/);
  if (d) { v.datos.dias_viaje = { valor: Number(d[1]), origen: 'camionero' }; entendi = true; }

  if (/aloj|hotel|dormir|pieza/.test(t)) {
    const n = leerMonto(t);
    if (n !== null) { v.alojamiento_dia = n; v.alojamiento_origen = 'camionero'; entendi = true; }
  } else if (/cobr|precio|cobrar|vale|sale/.test(t)) {
    const n = leerMonto(t);
    if (n !== null) { v.precio_cliente = { valor: n, origen: 'camionero' }; entendi = true; }
  }

  if (/solo\s+ida|sin\s+vuelta/.test(t)) { v.datos.incluye_retorno = false; entendi = true; }
  if (/con\s+vuelta|ida\s+y\s+vuelta/.test(t)) { v.datos.incluye_retorno = true; entendi = true; }

  const dest = texto.match(/(?:es|va|hasta|destino(?:\s+es)?)\s+(?:a\s+)?([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+(?:\s+[A-ZÁÉÍÓÚÑa-záéíóúñ]+)?)$/);
  if (dest && RUTAS[sinTilde(dest[1])]) { v.datos.destino = capital(dest[1]); v.ruta = rutaDe(v.datos); entendi = true; }

  const carga = t.match(/(\d+[.,]?\d*)\s*(toneladas|tonelada|ton)\b/);
  if (carga) { v.datos.carga = `${carga[1].replace('.', ',')} t`; entendi = true; }

  if (!entendi) {
    throw new ApiError({ status: 422, codigo: 'no_entendi', mensaje: 'No entendí qué cambiar. Prueba con "son 3 días" o "le cobro 900 lucas".' });
  }
  return vista(calcular(v));
}

export async function aceptarBorrador(id) {
  await espera(600);
  const v = buscar(id);
  v.estado = 'aceptado';
  const aceptadas = [...VIAJES.values()].filter((x) => !x.ejemplo && x.estado !== 'borrador').length;
  const paso = v.datos.paradas.length ? ` pasando por ${v.datos.paradas.join(' y ')}` : '';
  const ruta = `${v.datos.origen} a ${v.datos.destino}${paso}`;
  const saludo = v.datos.cliente ? `Hola ${v.datos.cliente}` : 'Hola';
  const carga = v.datos.carga ? ` (${v.datos.carga})` : '';
  const monto = '$ ' + v.precio_cliente.valor.toLocaleString('es-CL');
  return {
    estado: 'aceptado',
    mensaje_cliente: `${saludo}, el flete ${ruta}${carga} sale ${monto} IVA incluido. ¿Lo confirmamos?`,
    cotizaciones_gratis_restantes: Math.max(0, 3 - aceptadas),
  };
}

export async function respuestaCliente(id, acepto) {
  await espera(400);
  const v = buscar(id);
  v.estado = acepto ? 'cliente_acepto' : 'cliente_rechazo';
  return { estado: v.estado };
}

export async function listarViajes() {
  await espera(300);
  return [...VIAJES.values()]
    .filter((v) => v.estado !== 'borrador')
    .sort((a, b) => b.viaje_id - a.viaje_id)
    .map((v) => ({
      viaje_id: v.viaje_id,
      origen: v.datos.origen,
      destino: v.datos.destino,
      estado: v.estado,
      precio_cliente: v.precio_cliente.valor,
      ganancia: v.ganancia,
    }));
}

export async function obtenerViaje(id) {
  await espera(300);
  return vista(buscar(id));
}
