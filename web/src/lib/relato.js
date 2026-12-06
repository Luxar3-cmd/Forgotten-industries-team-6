// Lo que la IA dice sobre una cotización: qué entendió, qué cambió, qué le falta y de dónde sale
// cada número. Todo se arma con los datos del backend; aquí no se calcula ningún monto.

import { focoCamion } from './flota.js';
import { plata, conSigno, km, dias, noches, pct, fechaLarga, paradasDe } from './formato.js';

const limpiar = (s) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const lista = (xs) => (xs.length <= 1 ? xs.join('') : `${xs.slice(0, -1).join(', ')} y ${xs[xs.length - 1]}`);
const num = (n) => String(n).replace('.', ',');

// Avisos del pronóstico en la ruta (backend/app/modulos/cotizador/clima.py).
export const esClima = (a) => /seg[uú]n Open-Meteo/i.test(a);

// ---------------------------------------------------------------- qué falta
// El backend avisa «Falta el monto de X: no lo sumé.» por cada costo que el camionero no ha dicho.
export function faltantesDe(b) {
  const sinMonto = [], otros = [];
  for (const a of b.avisos || []) {
    const m = a.match(/^Falta el monto de (.+?): no lo sumé\.?$/i);
    if (m) sinMonto.push(m[1].replace(/\s*\(.*\)$/, '').replace(/\bsoap\b/i, 'SOAP')); else otros.push(a);
  }
  return { sinMonto, otros };
}

function fraseFaltantes(sinMonto) {
  if (!sinMonto.length) return null;
  return sinMonto.length === 1
    ? `No sumé ${sinMonto[0]} porque no sé cuánto pagas. Si me lo dices, lo agrego.`
    : `No sumé ${sinMonto.length} costos porque no sé cuánto pagas: ${lista(sinMonto)}. Si me los dices, los agrego.`;
}

// Con un precio dictado bajo el costo se pierde plata: se dice siempre, en voz alta y con el monto.
export function frasePrecio(b) {
  if (b.ganancia_cotizada < 0) {
    return `Ojo: con ${plata(b.precio_cliente)} pierdes ${plata(-b.ganancia_cotizada)}, porque el viaje te cuesta ${plata(b.costo_total)}.`;
  }
  return `Son ${plata(b.precio_cliente)} para el cliente. Te quedan ${plata(b.ganancia_cotizada)}.`;
}

// ---------------------------------------------------------------- resumen al cotizar
export function resumen(b) {
  const v = b.viaje || {};
  const entendi = [
    paradasDe(v).join(' a '),
    v.fecha && `el ${fechaLarga(v.fecha)}`,
    v.carga_descripcion && `con ${v.carga_descripcion}`,
    v.peso_t && `${num(v.peso_t)} toneladas`,
  ].filter(Boolean).join(', ');
  const { sinMonto, otros } = faltantesDe(b);
  // El clima se dice siempre: es lo único que puede cambiar el viaje sin que el camionero lo sepa.
  const clima = otros.find(esClima) || null;
  const resto = otros.filter((a) => !esClima(a));
  return [
    `Entendí: ${entendi}.`,
    frasePrecio(b),
    clima,
    fraseFaltantes(sinMonto) || resto[0] || null,
    'Dime si quieres ajustar algo.',
  ];
}

// ---------------------------------------------------------------- qué cambió con una corrección
const DERIVADOS = new Set(['Costo total', 'Precio al cliente', 'Ganancia cotizada', 'Combustible', 'Peajes', 'Distancia (km)']);
const NOMBRE = {
  'Peso (t)': 'el peso de la carga', Carga: 'la carga', Fecha: 'la fecha', Origen: 'el origen', Destino: 'el destino',
  Paradas: 'las paradas', Cliente: 'el cliente', Retorno: 'el retorno', 'Días de viaje': 'los días de viaje',
  'Hora de salida': 'la hora de salida', 'Precio del diésel': 'el precio del diésel',
};
const esMonto = (c) => !NOMBRE[c.concepto] && c.concepto !== 'Margen' && typeof (c.despues ?? c.antes) === 'number';

function valor(c, v) {
  if (v == null || v === '') return 'nada';
  if (typeof v === 'boolean') return v ? 'sí' : 'no';
  if (c.concepto === 'Peso (t)') return `${num(v)} toneladas`;
  if (c.concepto === 'Días de viaje') return dias(v);
  if (c.concepto === 'Fecha') return fechaLarga(v) || v;
  if (c.concepto === 'Margen') return pct(v);
  if (c.concepto === 'Precio del diésel' || esMonto(c)) return plata(v);
  return String(v);
}

function fraseCambio(c) {
  if (c.concepto === 'Precio fijado') return `Dejé el precio en ${plata(c.despues)}, como dijiste.`;
  const que = NOMBRE[c.concepto] || c.concepto.toLowerCase();
  const vacio = c.antes == null || c.antes === '' || c.antes === 0;
  if (c.despues == null || c.despues === '' || (esMonto(c) && c.despues === 0)) return `Quité ${que}.`;
  if (vacio) return esMonto(c) ? `Agregué ${que}: ${valor(c, c.despues)} en este viaje.` : `Anoté ${que}: ${valor(c, c.despues)}.`;
  return `Cambié ${que} de ${valor(c, c.antes)} a ${valor(c, c.despues)}.`;
}

// De todos los cambios que informa el backend, los que el camionero provocó. Si cambió un dato del
// viaje (días, fecha, carga), los costos que se movieron son consecuencia y no se cuentan aparte.
export function causasDe(cambios) {
  const propios = (cambios || []).filter((c) => !DERIVADOS.has(c.concepto));
  let datos = propios.filter((c) => NOMBRE[c.concepto]);
  // Con otra ruta cambia la estación donde se carga, y con ella el precio del diésel: es consecuencia.
  if (datos.some((c) => ['Origen', 'Destino', 'Paradas', 'Retorno'].includes(c.concepto))) {
    datos = datos.filter((c) => c.concepto !== 'Precio del diésel');
  }
  return datos.length ? datos : propios;
}

// Costos que se movieron aunque lo dicho no mueve el precio (carga, peso, cliente): vienen de un
// cambio en los costos del perfil hecho entre medio. Se dicen aparte, para que el precio no suba sin explicación.
const NO_MUEVE = new Set(['Peso (t)', 'Carga', 'Cliente', 'Hora de salida', 'Fecha']);
function arrastradosDe(cambios) {
  const propios = (cambios || []).filter((c) => !DERIVADOS.has(c.concepto));
  const datos = propios.filter((c) => NOMBRE[c.concepto]);
  if (!datos.length || !datos.every((c) => NO_MUEVE.has(c.concepto))) return [];
  return propios.filter((c) => !NOMBRE[c.concepto]);
}

function fraseArrastre(c) {
  const suma = c.despues ? `ahora suma ${plata(c.despues)} en este viaje` : 'ya no suma en este viaje';
  return `Ojo: ${c.concepto.toLowerCase()} ${suma}. Eso viene de tus costos, no de lo que dijiste recién.`;
}

// Devuelve { lineas: lo que dice la IA, chip: el texto corto del ajuste, cambio: si algo cambió }.
// Un precio dictado mueve el margen como consecuencia: la causa que se cuenta es el precio.
export const fijoPrecio = (antes, b) => b.precio_origen === 'dictado' && b.precio_cliente !== antes.precio_cliente;

export function narrarCambios(cambios, antes, b, textoDicho = '') {
  // Un cambio que se ve igual antes y después (margen «de $0 a $0») no se cuenta.
  let propios = causasDe(cambios).filter((c) => valor(c, c.antes) !== valor(c, c.despues));
  if (fijoPrecio(antes, b)) {
    propios = [{ concepto: 'Precio fijado', antes: antes.precio_cliente, despues: b.precio_cliente }, ...propios.filter((c) => c.concepto !== 'Margen')];
  }
  const dif = b.precio_cliente - antes.precio_cliente;
  const precio = dif
    ? `El precio ${dif > 0 ? 'sube' : 'baja'} ${plata(Math.abs(dif))}: ahora son ${plata(b.precio_cliente)} y te quedan ${plata(b.ganancia_cotizada)}.`
    : `El precio no cambia: siguen siendo ${plata(b.precio_cliente)}.`;
  const perdida = b.ganancia_cotizada < 0 ? frasePrecio(b) : null;

  if (!propios.length && !dif) {
    const t = limpiar(textoDicho);
    const porque = /tonelad|peso|kilo/.test(t)
      ? `El peso de la carga ya lo tenía${antes.viaje?.peso_t ? `: ${num(antes.viaje.peso_t)} toneladas` : ''}. Va en el mensaje al cliente y no mueve el precio.`
      : 'Con eso no cambió nada en la cotización.';
    return { lineas: [porque, '¿Me lo dices de otra forma, o era otra cosa?'], chip: null, cambio: false };
  }

  const frases = propios.slice(0, 2).map(fraseCambio);
  frases.push(...arrastradosDe(cambios).slice(0, 2).map(fraseArrastre));
  if (propios.length > 2) frases.push(`Y ${propios.length - 2} cambio${propios.length > 3 ? 's' : ''} más, que ${propios.length > 3 ? 'están' : 'está'} en el detalle.`);
  // Un dato del viaje que no mueve el precio: se dice, para que no parezca que no pasó nada.
  const soloDato = !dif && propios.every((c) => ['Peso (t)', 'Carga', 'Cliente', 'Hora de salida', 'Fecha'].includes(c.concepto));
  const primero = propios[0];
  const chip = primero
    ? `${primero.concepto}: ${valor(primero, primero.despues)}${propios.length > 1 ? ` y ${propios.length - 1} más` : ''} · ${dif ? conSigno(dif) : 'mismo precio'}`
    : `Ajuste · ${dif ? conSigno(dif) : 'mismo precio'}`;
  // Si la corrección trae un aviso de clima nuevo (otra fecha u otra ruta), se dice.
  const climaAntes = new Set((antes.avisos || []).filter(esClima));
  const climaNuevo = (b.avisos || []).find((a) => esClima(a) && !climaAntes.has(a)) || null;
  return {
    lineas: [...frases, perdida || (soloDato ? 'Eso va en el mensaje al cliente; el precio no cambia.' : precio), climaNuevo, '¿Algo más?'].filter(Boolean),
    chip,
    cambio: true,
  };
}

// ---------------------------------------------------------------- explicar una parte de la cotización
const TEMAS = [
  ['exacto', /100 ?%|100 por ciento|\bexact[oa]s?\b|confiable|garantiz|se puede confiar|al peso\b/],
  ['falta', /que (te |me )?falta|que necesitas|que no sumaste|que supusiste|supuesto|aviso/],
  ['combustible', /diesel|petroleo|combustible|bencina|litro/],
  ['peajes', /peaje|\btag\b|portico/],
  ['margen', /margen|ganancia|me queda|te queda|gano\b/],
  ['dias', /\bdias?\b|noche|alojamiento|dormir/],
  ['carga', /tonelad|tonelaje|peso|carga|kilo/],
  ['ruta', /ruta|kilometr|\bkm\b|distancia|camino|por donde/],
  ['precio', /precio|total|cobr|tan caro|tan barato|costo del viaje|cuanto sale/],
];

// Lo que el camionero pregunta sobre la cotización. Devuelve { lineas, clave } (clave: la línea del
// detalle que se resalta) o null si no reconoce de qué habla.
export function explicarTema(texto, b, perfil) {
  const t = limpiar(texto);
  const foco = focoCamion(perfil);
  const linea = (b.lineas || []).find((l) => limpiar(l.nombre).split(/[\s()]+/).some((p) => p.length > 3 && t.includes(p)));
  if (linea) {
    if (!linea.monto) {
      return { clave: null, lineas: [`${linea.nombre}: no lo sumé porque no sé cuánto pagas.`, 'Dime el monto, por ejemplo «pago 300 mil al año», y lo agrego.'] };
    }
    return {
      clave: linea.clave,
      lineas: [
        `${linea.nombre}: ${linea.formula}. Son ${plata(linea.monto)}.`,
        linea.origen === 'tipico' ? 'Es un valor típico, no el tuyo. Si pagas otra cosa, dímelo y lo cambio.'
          : linea.origen === 'dictado' ? 'Ese monto me lo dijiste tú.' : null,
      ],
    };
  }
  const tema = (TEMAS.find(([, patron]) => patron.test(t)) || [])[0];
  const v = b.viaje || {};
  switch (tema) {
    case 'falta': {
      const { sinMonto, otros } = faltantesDe(b);
      const l = [fraseFaltantes(sinMonto), ...otros.slice(0, 2)].filter(Boolean);
      return { clave: null, lineas: l.length ? l : ['No me falta nada: usé todos tus costos.'] };
    }
    case 'combustible': {
      const c = b.combustible;
      return { clave: 'combustible', lineas: [
        `Diésel: ${num(c.litros)} litros a ${plata(c.precio_diesel_clp)} el litro. Son ${plata(c.monto)}.`,
        c.fuente ? `El precio es de hoy: ${c.fuente.replace(/a ≤\s?/, 'a menos de ')}.` : null,
        foco?.rendimiento_cargado_km_l ? `Los litros salen de tu rendimiento cargado: ${num(foco.rendimiento_cargado_km_l)} kilómetros por litro.` : null,
      ] };
    }
    case 'peajes': {
      const d = b.peajes.detalle || [];
      const caro = [...d].sort((x, y) => y.monto - x.monto)[0];
      const estimados = d.filter((p) => p.origen === 'estimado').length;
      return { clave: 'peajes', lineas: [
        `Peajes: ${d.length} en la ruta, con la tarifa de ${foco?.ejes || 'tus'} ejes. Son ${plata(b.peajes.monto)}.`,
        caro ? (/^\(|sin nombre/i.test(caro.nombre) ? `El más caro cuesta ${plata(caro.monto)}.` : `El más caro es ${caro.nombre.split(',')[0]}: ${plata(caro.monto)}.`) : null,
        estimados ? `${estimados} no ${estimados > 1 ? 'tienen' : 'tiene'} tarifa publicada y lo estimé con el promedio.` : null,
      ] };
    }
    case 'margen':
      return { clave: null, lineas: b.precio_origen === 'dictado'
        ? [`El precio lo fijaste tú: ${plata(b.precio_cliente)}.`, b.ganancia_cotizada < 0 ? frasePrecio(b) : `El viaje te cuesta ${plata(b.costo_total)}, así que te quedan ${plata(b.ganancia_cotizada)}.`]
        : [`Tu margen es ${pct(b.margen_pct)}.`, `El viaje te cuesta ${plata(b.costo_total)}. Con el margen queda en ${plata(b.precio_cliente)} y te quedan ${plata(b.ganancia_cotizada)}.`] };
    case 'dias':
      return { clave: null, lineas: [
        `Calculé ${dias(b.dias_viaje)}${b.noches ? ` y ${noches(b.noches)}` : ' y ninguna noche fuera'}.`,
        b.dias_origen === 'dictado' ? 'Los días me los dijiste tú.'
          : `Sale de las ${num(Math.round((b.ruta?.duracion_h || 0) * 10) / 10)} horas de manejo y de las ${num(perfil?.horas_manejo_dia ?? 8)} horas que manejas al día.`,
        'Si te quedas a dormir, dímelo y lo sumo.',
      ] };
    case 'carga':
      return { clave: null, lineas: [
        `Tengo anotado: ${v.carga_descripcion || 'carga sin descripción'}${v.peso_t ? `, ${num(v.peso_t)} toneladas` : ', sin peso'}.`,
        'El peso y la carga van en el mensaje al cliente. Por ahora no mueven el precio.',
      ] };
    case 'ruta':
      return { clave: null, lineas: [
        `La ruta es ${paradasDe(v).join(' a ')}: ${km(b.ruta.distancia_km)} y unas ${num(Math.round(b.ruta.duracion_h * 10) / 10)} horas de manejo.`,
        v.incluye_retorno ? 'Incluye el retorno.' : 'Es solo la ida. Si quieres cobrar el retorno, dímelo.',
      ] };
    case 'precio': {
      const [a, c] = [b.combustible && { n: 'el diésel', m: b.combustible.monto }, b.peajes && { n: 'los peajes', m: b.peajes.monto }].filter(Boolean).sort((x, y) => y.m - x.m);
      return { clave: null, lineas: [
        `El viaje te cuesta ${plata(b.costo_total)}. Lo que más pesa es ${a.n}: ${plata(a.m)}${c ? `, y después ${c.n}: ${plata(c.m)}` : ''}.`,
        `Con tu margen de ${pct(b.margen_pct)} queda en ${plata(b.precio_cliente)} para el cliente.`,
      ] };
    }
    case 'exacto': {
      // La respuesta sale de la base de conocimiento (backend/data/conocimiento.md, «Qué no hace»).
      const tipicos = (b.lineas || []).filter((l) => l.origen === 'tipico' && l.monto).length;
      return { clave: null, lineas: [
        'No es exacto: es una estimación con el diésel y los peajes del día, y tus costos.',
        tipicos === 1 ? 'Hay un valor típico que no es tuyo: si me dices el tuyo, queda más cerca.'
          : tipicos ? `Hay ${tipicos} valores típicos que no son tuyos: si me dices los tuyos, queda más cerca.`
          : 'Tú decides cuánto cobras: si quieres otro precio, dímelo.',
      ] };
    }
    default:
      return null;
  }
}
