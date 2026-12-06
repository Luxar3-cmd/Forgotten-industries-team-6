import { useEffect, useRef, useState } from 'react';
import * as api from './lib/api.js';
import { abrirMicrofono, escuchar } from './lib/voz.js';
import { decir, callar } from './lib/habla.js';
import { intencion, pareceCamion, siNo, traeFlete } from './lib/intencion.js';
import * as conductor from './lib/conductor.js';
import { plata, pct, fechaCorta, paradasDe } from './lib/formato.js';
import { resumen, narrarCambios, explicarTema, causasDe, frasePrecio, fijoPrecio } from './lib/relato.js';
import { fotoCamion } from './lib/fotoCamion.js';
import { anotar } from './lib/bitacora.js';
import Microfono from './componentes/Microfono.jsx';
import Subtitulo from './componentes/Subtitulo.jsx';
import TarjetaCotizacion, { lineasDe } from './componentes/TarjetaCotizacion.jsx';
import TarjetaPostViaje from './componentes/TarjetaPostViaje.jsx';
import HojaViajes from './componentes/HojaViajes.jsx';
import PantallaInicial from './componentes/PantallaInicial.jsx';
import Patente from './componentes/Patente.jsx';
import TarjetaFlota from './componentes/TarjetaFlota.jsx';
import { focoCamion } from './lib/flota.js';
import TarjetaCamion, { nombreCamion, rinde } from './componentes/TarjetaCamion.jsx';

const pausa = (ms) => new Promise((r) => setTimeout(r, ms));
const SIN_MOVIMIENTO = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
const HORAS_SUPUESTAS = 8; // horas de manejo al día cuando el camionero no las dice

// Lo que hay en pantalla. Una sola tarjeta viva; nada de pantallas.
const TARJETA_LIMPIA = {
  borrador: null, rev: {}, ajuste: null, detalle: false, calientes: [], ultimo: null,
  asentada: false, aceptado: null, respuesta: null, esperaPrecio: false,
  confirmar: null,         // { accion: 'mandar' | 'cliente_acepto' | 'cliente_rechazo' }: espera el «sí»
};
const INICIAL = {
  modo: 'reposo',          // 'reposo' (saludo) | 'conversacion' (tarjeta y subtítulo)
  sub: null,               // la frase actual de la IA
  mic: 'rest',             // rest | listen | open | think | ai | off
  ocupado: false,          // hay una consulta al backend en curso
  ...TARJETA_LIMPIA,
  primerUso: null,         // { flete, perfil }: falta el perfil para poder cotizar
  pendiente: null,         // texto de un flete al que le faltó un dato
  post: null,              // { id, ruta, fecha, precio, res, cerrado }
  camion: null,            // { propuesto, antes, foto, motivo, buscando }: espera el «sí, es ese»
  hoja: false, viajes: null, teclado: false, ayuda: false, aviso: null,
  suscripcion: false,      // se acabaron las cotizaciones gratis: la IA preguntó si quiere suscribirse
  flota: null,            // { propuesto, ultimoCambio, pendiente }: la gestión de la flota por voz
};

const formatear = (v) => (v == null ? 'nada' : typeof v === 'string' ? v : JSON.stringify(v));

// Claves de las líneas del detalle cuyo monto cambió entre dos cálculos.
function cambiadas(antes, despues) {
  const a = new Map(lineasDe(antes).map((l) => [l.clave, l.monto]));
  return lineasDe(despues).filter((l) => a.get(l.clave) !== l.monto).map((l) => l.clave);
}

// Qué puede decir el camionero ahora, según lo que hay en pantalla. La última frase es la invitación.
function guia(a) {
  if (a.flota) return ['¿Qué quieres cambiar en tu flota? Cuéntame: un camión, sus costos, lo que quieras.', 'Dime «listo» cuando termines.'];
  if (a.post && !a.post.cerrado) return ['Cuéntame si en el viaje pasó algo distinto a lo cotizado: una espera, un peaje extra, una pana.', 'Si salió tal cual, dime «salió todo bien».'];
  if (a.primerUso) return ['Para cotizar necesito conocer tu camión.', 'Dime la marca, cuántos ejes tiene y cuánto margen le sacas.'];
  if (a.borrador && !a.respuesta) {
    return [
      'Esta es tu cotización. Si algo no calza, corrígeme hablando: por ejemplo, «me quedo a dormir allá».',
      'Para guardarla di «está bien así». Para enviarla, «mándasela al cliente».',
    ];
  }
  return [
    'Soy Fletazo, tu cotizador de fletes.',
    'Calculo el diésel, los peajes y tus costos, y te digo cuánto cobrar y cuánto te queda.',
    'Cuéntame el viaje como te salga: de dónde a dónde y qué llevas.',
  ];
}

const VISTO = 'fletexible.presentado';
const yaPresentado = () => { try { return localStorage.getItem(VISTO) === '1'; } catch { return true; } };
const marcarPresentado = () => { try { localStorage.setItem(VISTO, '1'); } catch { /* sin almacenamiento */ } };

export default function App() {
  const [s, setS] = useState(INICIAL);
  const ref = useRef(INICIAL);          // el estado más reciente, para los pasos asíncronos
  const set = (parche) => {
    ref.current = { ...ref.current, ...(typeof parche === 'function' ? parche(ref.current) : parche) };
    setS(ref.current);
  };

  const [pal, setPal] = useState('papel');
  const [perfil, setPerfil] = useState(null);
  const perfilRef = useRef(null);       // el perfil más reciente, para los pasos asíncronos
  const ponerPerfil = (p) => { perfilRef.current = p; setPerfil(p); };
  const [vozIA, setVozIA] = useState(true);
  const vozRef = useRef(true);
  const manos = useRef(false);          // el camionero ya habló por el micrófono: la conversación sigue sola
  const escucha = useRef(null);         // la escucha en curso
  const apagar = useRef(false);         // el camionero apagó el micrófono a mano
  const tarea = useRef(0);
  const escenario = useRef(null);
  const micRef = useRef(null);
  const campo = useRef(null);
  const flotaCampo = useRef(null);

  // Paleta automática: Papel de día, Grafito de noche, según el teléfono y en vivo.
  useEffect(() => {
    const oscuro = matchMedia('(prefers-color-scheme: dark)');
    const poner = () => setPal(oscuro.matches ? 'grafito' : 'papel');
    poner();
    oscuro.addEventListener('change', poner);
    return () => oscuro.removeEventListener('change', poner);
  }, []);

  useEffect(() => { api.leerPerfil().then(ponerPerfil).catch(() => {}); }, []);

  // El ajuste («+1 noche · +$97.200») se va solo a los 14 s; el resalte del detalle, antes.
  useEffect(() => {
    if (!s.ajuste) return undefined;
    const id = setTimeout(() => set({ ajuste: null }), 14000);
    return () => clearTimeout(id);
  }, [s.ajuste]);
  useEffect(() => {
    if (!s.calientes.length) return undefined;
    const id = setTimeout(() => set({ calientes: [] }), 1600);
    return () => clearTimeout(id);
  }, [s.calientes]);

  useEffect(() => {
    const tecla = (e) => {
      if (e.key !== 'Escape') return;
      const a = ref.current;
      if (a.ayuda) set({ ayuda: false });
      else if (a.teclado) set({ teclado: false });
      else if (a.hoja) set({ hoja: false });
    };
    document.addEventListener('keydown', tecla);
    return () => document.removeEventListener('keydown', tecla);
  }, []);

  // ---------------------------------------------------------------- desplazamiento
  // No se usa scrollIntoView (mueve todo el contenedor): se mueve el escenario a mano, dejando
  // 84 px arriba por el subtítulo y 64 px abajo por el micrófono.
  const mover = (top) => escenario.current?.scrollTo({ top: Math.max(0, top), behavior: SIN_MOVIMIENTO ? 'auto' : 'smooth' });
  const verTotal = () => {
    const st = escenario.current, t = st?.querySelector('[data-r="total"]'), c = st?.querySelector('#card');
    if (!st || !t || !c) return;
    const sr = st.getBoundingClientRect(), tr = t.getBoundingClientRect(), cr = c.getBoundingClientRect(), y = st.scrollTop;
    const lo = y + tr.bottom - (sr.bottom - 72), hi = y + tr.top - sr.top - 84;
    mover(Math.min(Math.max(y + cr.top - sr.top - 84, lo), hi));
  };
  const verDesde = (selector) => {
    const st = escenario.current, el = st?.querySelector(selector);
    if (!st || !el) return;
    mover(st.scrollTop + el.getBoundingClientRect().top - st.getBoundingClientRect().top - 84);
  };

  // ---------------------------------------------------------------- hablar y escuchar
  // luego: 'escuchar' (abre el micrófono si la conversación es por voz) | 'pensar' | 'apagar'
  const habla = async (lineas, { luego = 'escuchar' } = {}) => {
    anotar('ia', { lineas: lineas.filter(Boolean) });
    conductor.recordar('ia', lineas.filter(Boolean).join(' '));
    const completo = await decir(lineas.filter(Boolean), {
      conVoz: vozRef.current,
      onLinea: (t) => set({ sub: t, mic: 'ai' }),
    });
    if (!completo) { anotar('ia_cortada'); return false; } // la cortaron: quien la cortó decide qué sigue
    if (luego === 'pensar') set({ mic: 'think' });
    else if (luego === 'escuchar' && manos.current) abrirEscucha();
    else set({ mic: ref.current.modo === 'reposo' ? 'rest' : 'off' });
    return true;
  };
  // Última frase de un paso: suelta el «ocupado» para que se pueda interrumpir tocando el micrófono.
  const cierre = (lineas, opciones) => { set({ ocupado: false }); return habla(lineas, opciones); };

  const microfonoApagado = () => set({ mic: ref.current.modo === 'reposo' ? 'rest' : 'off' });

  const abrirEscucha = async () => {
    try {
      await abrirMicrofono();
    } catch (e) {
      manos.current = false;
      set({
        modo: 'conversacion', mic: 'off',
        sub: e.codigo === 'sin_permiso'
          ? 'No tengo permiso para usar el micrófono. Puedes escribirme con el teclado.'
          : 'No encuentro un micrófono. Puedes escribirme con el teclado.',
      });
      return;
    }
    apagar.current = false;
    set({ mic: 'open' });
    const e = escuchar({
      onNivel: (n) => micRef.current?.style.setProperty('--amp', n.toFixed(3)),
      onVoz: () => set({ mic: 'listen' }),
    });
    escucha.current = e;
    const audio = await e.promesa;
    if (escucha.current === e) escucha.current = null;
    if (!audio) {
      anotar('escucha_vacia', { apagado_a_mano: apagar.current });
      if (apagar.current) microfonoApagado(); else silencio();
      return;
    }
    set({ mic: 'think' });
    let texto = '';
    try {
      // Si la IA acaba de preguntar algo, un «sí» o un «dale» solos valen como respuesta.
      const pregunto = !!(conductor.esperaDe(ref.current) || conductor.ultimaPregunta());
      texto = ((await api.transcribir(audio, pregunto)).texto || '').trim();
    } catch (err) {
      await fallo(err);
      return;
    }
    anotar('escuchado', { texto, bytes_audio: audio.size });
    if (!texto) { silencio(); return; }
    entender(texto);
  };

  // Nadie habló: si hay una cotización lista, se guarda sola; si la IA esperaba una respuesta, queda esperando.
  const silencio = () => {
    const a = ref.current;
    const lista = a.borrador && a.rev.total && !a.asentada && !a.esperaPrecio && !a.primerUso && !a.camion;
    if (lista) asentar(); else microfonoApagado();
  };

  const tocarMicrofono = () => {
    const a = ref.current;
    anotar('toque', { que: 'microfono', mic: a.mic, ocupado: a.ocupado });
    if (a.ocupado || a.mic === 'think') return;
    if (a.mic === 'listen') { escucha.current?.terminar(); return; }
    if (a.mic === 'open') { apagar.current = true; escucha.current?.cancelar(); return; }
    // Si la IA hablaba, el toque solo la calla: el micrófono se abre con el toque siguiente. Antes se
    // abría en el mismo toque, en un estado que se ve casi igual que apagado, y el segundo toque lo cerraba.
    if (a.mic === 'ai') { callar(); set({ mic: 'off' }); return; }
    callar();
    manos.current = true;
    if (a.modo === 'reposo' && !yaPresentado()) { presentar(); return; }
    abrirEscucha();
  };

  // La primera vez, la IA se presenta y dice qué espera oír. Se salta tocando el micrófono.
  const presentar = async () => {
    marcarPresentado();
    try { await abrirMicrofono(); } catch { /* el aviso de permiso sale al abrir la escucha */ }
    set({ modo: 'conversacion', ayuda: false });
    await habla(['Hola.', ...guia(ref.current)]);
  };
  const explicarUso = () => {
    callar();
    set({ modo: 'conversacion', ayuda: false });
    habla(guia(ref.current));
  };

  const fallo = async (err) => {
    console.error(err);
    anotar('fallo', { codigo: err?.codigo, detalle: err?.detalle || String(err?.message || err), pila: err instanceof api.ApiError ? undefined : String(err?.stack || '').slice(0, 600) });
    let lineas = ['Algo falló de mi lado. Dímelo de nuevo.'];
    if (err instanceof api.ApiError) {
      lineas = err.pregunta && err.pregunta.startsWith(err.detalle) ? [err.pregunta] : [err.detalle, err.pregunta];
      if (err.codigo === 'datos_faltantes') lineas = ['Me falta saber de dónde a dónde es el flete.', 'Por ejemplo: «de Santiago a Rancagua, mañana, con diez toneladas».'];
      if (err.codigo === 'sin_cotizaciones_gratis') set({ suscripcion: true });
    }
    set({ modo: 'conversacion' });
    await cierre(lineas);
  };

  // ---------------------------------------------------------------- entender una frase
  const entender = async (frase) => {
    const texto = frase.trim();
    if (texto && ref.current.ocupado) anotar('ignorado_ocupado', { texto });
    if (!texto || ref.current.ocupado) return;
    callar();
    conductor.recordar('camionero', texto);
    const yo = ++tarea.current;
    set({ ocupado: true, mic: 'think', modo: 'conversacion', teclado: false, ayuda: false });
    try {
      await despachar(texto);
    } catch (err) {
      await fallo(err);
    } finally {
      if (tarea.current === yo) set({ ocupado: false });
    }
  };

  // Quién atiende cada frase. Lo claro se resuelve aquí, sin esperar a nadie: un flete nuevo, una orden
  // corta, un sí o un no a lo que la IA preguntó. Lo demás lo decide el conductor (POST /conversacion/turno),
  // que entiende dudas, comentarios y frases que no son datos. Si el conductor falla o tarda, decide
  // `despacharDirecto`, como antes del conductor.
  const despachar = async (texto) => {
    const a = ref.current;
    const que = intencion(texto);
    anotar('frase', {
      texto, intencion: que,
      pantalla: {
        modo: a.modo, borrador: a.borrador?.id ?? null, precio: a.borrador?.precio_cliente ?? null, asentada: a.asentada,
        aceptado: !!a.aceptado, respuesta: a.respuesta, esperaPrecio: a.esperaPrecio, primerUso: !!a.primerUso,
        camion: !!a.camion, post: a.post ? { id: a.post.id, cerrado: a.post.cerrado } : null, pendiente: a.pendiente,
        confirmar: a.confirmar?.accion ?? null, suscripcion: a.suscripcion,
      },
    });
    // Editando la flota, todo lo dicho es sobre la flota: lo resuelve su propio flujo.
    if (a.flota) return despacharDirecto(texto, que);
    const sn = siNo(texto);
    if (a.confirmar && sn) return sn === 'si' ? confirmarPropuesta() : descartarPropuesta();
    if (a.camion && sn) return responderCamion(texto);
    const esperando = conductor.esperaDe(a);
    // Flete nuevo sin nada pendiente: directo a cotizar, sin sumar la espera del conductor.
    if (que === 'libre' && !esperando && (!a.borrador || a.respuesta) && (traeFlete(texto) || a.pendiente)) {
      return despacharDirecto(texto, que);
    }
    // Órdenes cerradas («mándasela», «mis viajes», «deshaz eso»): solo valen en frases cortas.
    if (!['libre', 'duda', 'saludo', 'ayuda'].includes(que)) return despacharDirecto(texto, que);
    // Una pregunta corta sobre la cotización se explica con sus datos; una larga puede ser un comentario.
    if (que === 'duda' && a.borrador && !esperando && texto.split(/\s+/).length <= 12) return explicar(texto);
    if (que === 'libre' && pareceCamion(texto) && !a.primerUso) return despacharDirecto(texto, que);

    const t0 = performance.now();
    let d;
    try {
      d = await conductor.decidir(texto, ref.current, perfilRef.current);
    } catch (err) {
      anotar('conductor', { respaldo: true, codigo: err?.codigo, ms: Math.round(performance.now() - t0) });
      if (a.suscripcion) return cierre(['Todavía no se puede pagar desde la app.']);
      return despacharDirecto(texto, que);
    }
    anotar('conductor', { accion: d.accion, ajuste: d.ajuste, ms: Math.round(performance.now() - t0) });
    return ejecutar(d, texto);
  };

  // La acción que eligió el conductor, con los mismos pasos que usa el resto de la app.
  const ejecutar = async (d, texto) => {
    const a = ref.current;
    // Dijo otra cosa que no responde a la propuesta: se olvida. Una duda entremedio no la borra.
    const sigue = d.accion === 'responder' || d.accion.startsWith('confirmar_') || d.accion.startsWith('proponer_');
    if (a.confirmar && !sigue) set({ confirmar: null });
    switch (d.accion) {
      case 'cotizar': return crear(a.pendiente ? `${a.pendiente}. ${texto}` : texto);
      case 'corregir': return corregir(texto);
      case 'deshacer': return deshacer();
      case 'guardar': return asentar();
      case 'explicar': return explicar(texto);
      case 'otro_precio': return otroPrecio(texto);
      // Mandar o anotar la respuesta del cliente cierra la cotización: se pregunta antes.
      case 'proponer_mandar':
      case 'proponer_cliente_acepto':
      case 'proponer_cliente_rechazo':
        set({ confirmar: { accion: d.accion.replace('proponer_', '') } });
        return cierre(d.respuesta);
      case 'confirmar_si': return confirmarPropuesta();
      case 'confirmar_no': return descartarPropuesta();
      case 'perfil': return responderPerfil(texto);
      case 'camion': return (await proponerCamion(texto)) ? undefined : cierre(['No noté un cambio en tu camión.', 'Dime la marca, el modelo o cuántos ejes tiene.']);
      case 'camion_si': return guardarCamion();
      case 'camion_no': return descartarCamion();
      case 'post_viaje': return cerrarViaje(texto);
      case 'ver_viajes': return abrirViajes(true);
      case 'nuevo': return nuevo();
      default: return cierre(d.respuesta?.length ? d.respuesta : guia(a).slice(-1));
    }
  };

  const confirmarPropuesta = () => {
    const p = ref.current.confirmar;
    set({ confirmar: null });
    if (p?.accion === 'mandar') return mandar();
    if (p?.accion === 'cliente_acepto') return responder(true);
    if (p?.accion === 'cliente_rechazo') return responder(false);
    return cierre(guia(ref.current).slice(-1));
  };
  const descartarPropuesta = () => {
    set({ confirmar: null });
    return cierre(['Listo, no hago nada.', guia(ref.current).slice(-1)[0]]);
  };

  // Cómo se decidía antes del conductor: el estado de la pantalla y unas pocas órdenes cerradas.
  const despacharDirecto = async (texto, que = intencion(texto)) => {
    if (ref.current.confirmar) set({ confirmar: null }); // la propuesta pendiente no sobrevive a otra orden
    const a = ref.current;
    if (que === 'saludo') return cierre(['Hola.', ...guia(a).slice(-1)]);
    if (que === 'ayuda') return cierre(guia(a));
    if (que === 'duda') return a.borrador ? explicar(texto) : cierre(guia(a));
    if (a.camion) return responderCamion(texto);
    if (a.flota) return responderFlota(texto);
    if (que === 'viajes') return abrirViajes(true);
    if (que === 'perfil') { abrirPerfil(); return undefined; }
    if (a.post && !a.post.cerrado) return cerrarViaje(texto);
    if (a.primerUso) return responderPerfil(texto);
    if (a.esperaPrecio) return otroPrecio(texto);
    if (que === 'libre' && pareceCamion(texto) && await proponerCamion(texto)) return undefined;
    const viva = a.borrador && !a.respuesta;
    if (viva) {
      if (que === 'nuevo') return nuevo();
      if (que === 'guardar') return asentar();
      if (que === 'mandar') return mandar();
      if (que === 'cliente_acepto') return responder(true);
      if (que === 'cliente_rechazo') return responder(false);
      if (que === 'otro_precio') return pedirPrecio(texto);
      if (!a.aceptado) return que === 'deshacer' ? deshacer() : corregir(texto);
    }
    if (que === 'nuevo') return nuevo();
    if (que !== 'libre') return cierre(['No tengo una cotización abierta.', 'Cuéntame el flete y la armo.']);
    return crear(a.pendiente ? `${a.pendiente}. ${texto}` : texto);
  };

  // ---------------------------------------------------------------- cotizar
  const crear = async (texto) => {
    set({ ...TARJETA_LIMPIA, post: null });
    const anuncio = habla(['Déjame calcular.'], { luego: 'pensar' });
    let b;
    try {
      b = await api.crearBorrador(texto);
    } catch (err) {
      await anuncio;
      if (err.codigo === 'perfil_incompleto') {
        set({ primerUso: { flete: texto, perfil: null } });
        return cierre(['Es tu primera cotización.', '¿Qué camión tienes y cuánto margen le sacas?']);
      }
      if (err.codigo === 'datos_faltantes' || err.codigo === 'lugar_no_encontrado' || err.codigo === 'camion_ambiguo') set({ pendiente: texto });
      throw err;
    }
    await anuncio;
    set({ pendiente: null, suscripcion: false });
    await mostrar(b);
    return cierre(resumen(b));
  };

  // La tarjeta se arma por partes: ruta, mapa, total que cuenta, y lo demás.
  const mostrar = async (b, extra = {}) => {
    set({ ...TARJETA_LIMPIA, post: null, modo: 'conversacion', borrador: b, rev: { ruta: true }, ...extra });
    await pausa(450);
    set((a) => ({ rev: { ...a.rev, meta: true, mapa: true } }));
    await pausa(950);
    set((a) => ({ rev: { ...a.rev, total: true } }));
    await pausa(500);
    set((a) => ({ rev: { ...a.rev, det: true, cli: true } }));
    await pausa(560);
    verTotal();
  };

  const corregir = async (texto, { silencioso = false } = {}) => {
    const antes = ref.current.borrador;
    const r = await api.corregir(antes.id, texto);
    if (r.aclaracion) { await cierre([r.aclaracion.pregunta]); return null; }
    const b = r.borrador;
    const relato = narrarCambios(r.cambios, antes, b, texto);
    set({
      borrador: b, asentada: false,
      calientes: cambiadas(antes, b),
      ajuste: relato.chip ? { texto: relato.chip, deshacer: !silencioso } : null,
      ultimo: silencioso || !relato.cambio ? ref.current.ultimo : { cambios: r.cambios, relato: relato.lineas.slice(0, -1), precioAntes: antes.precio_cliente, fijo: fijoPrecio(antes, b), origenAntes: antes.precio_origen },
    });
    if (silencioso) { set({ ultimo: null }); return b; }
    if (!ref.current.detalle) setTimeout(verTotal, 80);
    return cierre(relato.lineas);
  };

  // No hay ruta para deshacer: se manda la corrección inversa con los valores de antes.
  const deshacer = async () => {
    const u = ref.current.ultimo;
    if (!u?.cambios?.length) return cierre(['No hay nada que deshacer.']);
    // Solo se devuelve lo que el camionero cambió; los costos que se movieron por eso vuelven solos.
    // Con un precio dictado, el margen se movió solo: se devuelve el precio, no el margen.
    const partes = causasDe(u.cambios).filter((c) => !(u.fijo && c.concepto === 'Margen')).map((c) => `${c.concepto}: vuelve a ${formatear(c.antes)}`);
    if (u.fijo) partes.unshift(u.origenAntes === 'dictado' ? `Le cobro ${u.precioAntes} pesos por el viaje` : 'Ya no fijo el precio: vuelve al precio calculado');
    const texto = 'Deshaz el último cambio. ' + partes.join('. ') + '.';
    const b = await corregir(texto, { silencioso: true });
    if (!b) return undefined; // el backend pidió una aclaración y la IA ya la preguntó
    if (b.precio_cliente !== u.precioAntes) {
      set({ ajuste: null });
      return cierre([`No pude dejarla tal como estaba: quedó en ${plata(b.precio_cliente)} y antes eran ${plata(u.precioAntes)}.`, 'Dime qué valor quieres y lo corrijo.']);
    }
    set({ ajuste: { texto: 'Cambio deshecho' } });
    return cierre(['Listo, la dejé como estaba.', frasePrecio(b)]);
  };

  // Responde una pregunta sobre la cotización con sus propios datos y resalta la línea de la que habla.
  const explicar = (texto = '') => {
    const a = ref.current, b = a.borrador;
    if (/que (agregaste|cambi|paso|hiciste|anotaste)/.test(texto.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase())) {
      return cierre(a.ultimo?.relato || ['Todavía no cambio nada: esta es la cotización tal como la calculé.']);
    }
    const tema = explicarTema(texto, b, perfil);
    if (tema) {
      if (tema.clave) {
        set({ detalle: true, calientes: [tema.clave] });
        setTimeout(() => verDesde('#more'), 520);
      }
      return cierre(tema.lineas);
    }
    set({ detalle: true });
    setTimeout(() => verDesde('#more'), 520);
    const [x, y] = [...lineasDe(b)].sort((m, n) => n.monto - m.monto);
    return cierre([
      x && `Lo que más pesa es ${x.nombre.toLowerCase()}: ${plata(x.monto)}.`,
      y && `Después viene ${y.nombre.toLowerCase()}: ${plata(y.monto)}.`,
      `El viaje te cuesta ${plata(b.costo_total)} y con tu margen de ${pct(b.margen_pct)} queda en ${plata(b.precio_cliente)}.`,
      'Pregúntame por cualquier línea: el diésel, los peajes, lo que falta.',
    ]);
  };

  const asentar = async () => {
    const dicho = await cierre(['Quedó guardada.'], { luego: 'apagar' });
    if (!dicho) return;
    set({ asentada: true, ajuste: null, detalle: false, sub: null, mic: 'off' });
    mover(0);
  };

  // Empieza de cero y lo dice: si no, la pantalla vuelve al inicio en silencio y parece que no entendió.
  const nuevo = () => {
    callar();
    set({ ...INICIAL, modo: 'conversacion', viajes: ref.current.viajes });
    return cierre(['Listo, empecemos otro.', 'Cuéntame el flete: de dónde a dónde y qué llevas.']);
  };

  // ---------------------------------------------------------------- mandar y respuesta del cliente
  // «aceptar» se llama lo más tarde posible: después ya no se puede corregir el precio.
  const asegurarAceptado = async () => {
    const a = ref.current;
    if (a.aceptado) return a.aceptado;
    const r = await api.aceptar(a.borrador.id);
    set({ aceptado: r, ajuste: null });
    return r;
  };

  const mandar = async (ventana) => {
    const r = await asegurarAceptado();
    const url = `https://wa.me/?text=${encodeURIComponent(r.mensaje_cliente)}`;
    const abierta = ventana || window.open(url, '_blank', 'noopener');
    if (ventana) ventana.location = url;
    set({ asentada: true, detalle: false });
    return cierre([abierta ? 'Listo. Te dejé el mensaje en WhatsApp para que lo mandes.' : 'El mensaje está listo. Toca «Mandar por WhatsApp».'], { luego: 'apagar' });
  };

  const responder = async (acepto) => {
    await asegurarAceptado();
    await api.respuestaCliente(ref.current.borrador.id, acepto);
    set({ respuesta: acepto ? 'acepto' : 'rechazo', asentada: true, detalle: false, esperaPrecio: false });
    mover(0);
    return cierre(acepto
      ? ['Anotado: el cliente aceptó.', 'Cuando termines el viaje, cuéntame cómo te fue.']
      : ['Anotado: el cliente no aceptó.'], { luego: 'apagar' });
  };

  const pedirPrecio = (texto = '') => {
    const a = ref.current;
    if (a.aceptado) return cierre([`Esa cotización ya salió por ${plata(a.borrador.precio_cliente)}.`, 'Si cambió el precio, cotízala de nuevo.']);
    if (/\d|lucas|mil\b|millon/i.test(texto)) return otroPrecio(texto);
    set({ esperaPrecio: true });
    return cierre(['¿En cuánto quedaron?']);
  };

  const otroPrecio = async (texto) => {
    set({ esperaPrecio: false });
    const antes = ref.current.borrador;
    const r = await api.corregir(antes.id, `El cliente pidió otro precio. El precio final para el cliente queda en: ${texto}`);
    if (r.aclaracion) { set({ esperaPrecio: true }); return cierre([r.aclaracion.pregunta]); }
    const b = r.borrador;
    if (b.precio_cliente === antes.precio_cliente) { set({ esperaPrecio: true }); return cierre(['No entendí el monto.', '¿En cuánto quedaron?']); }
    set({ borrador: b, calientes: [], ajuste: { texto: `Otro precio: ${plata(b.precio_cliente)}` } });
    await asegurarAceptado();
    await api.respuestaCliente(b.id, true);
    set({ respuesta: 'acepto', asentada: true, detalle: false });
    mover(0);
    return cierre([`Anotado: cerraron en ${plata(b.precio_cliente)}.`, b.ganancia_cotizada < 0 ? frasePrecio(b) : `Te quedan ${plata(b.ganancia_cotizada)}.`, 'Cuando termines el viaje, cuéntame cómo te fue.'], { luego: 'apagar' });
  };

  // ---------------------------------------------------------------- el camión: «¿es este?»
  // Una frase sobre el camión no es una corrección del flete: se propone el cambio en el perfil,
  // se muestra con una foto de referencia y no se guarda hasta que el camionero confirma.
  // Devuelve false si la frase no cambiaba ni la marca ni el modelo: sigue su camino normal.
  const proponerCamion = async (texto) => {
    const actual = perfilRef.current;
    if (!actual) return false;
    let r;
    try { r = await api.extraerPerfil(texto, actual); } catch { return false; }
    const igual = (x, y) => (x || '').toLowerCase() === (y || '').toLowerCase();
    const propuesta = r.perfil?.camiones || [];
    const previo = (nc) => (actual.camiones || []).find((pc) => pc.id === nc.id);
    const c = propuesta.find((nc) => {
      const prev = previo(nc);
      if (!prev) return true;  // camión nuevo
      return !igual(prev.marca, nc.marca) || !igual(prev.modelo, nc.modelo) || !igual(prev.alias, nc.alias);
    });
    if (!c) {
      // «el camión tiene dos ejes»: cambian los números, no el modelo. También se propone, sin buscar foto.
      const n = propuesta.find((nc) => {
        const prev = previo(nc);
        return prev && (nc.ejes !== prev.ejes || nc.rendimiento_cargado_km_l !== prev.rendimiento_cargado_km_l);
      });
      return n ? proponerNumeros(r.perfil, n, previo(n), propuesta.length > 1) : false;
    }
    const antes = previo(c) || {};

    set({ camion: { propuesto: r.perfil, c, antes, foto: null, motivo: null, buscando: true } });
    mover(0);
    const { foto, motivo } = await fotoCamion(c.marca, c.modelo);
    if (!ref.current.camion) return true;
    set({ camion: { ...ref.current.camion, foto, motivo, buscando: false } });
    const nombre = nombreCamion(c);
    const mismos = c.ejes === antes.ejes && c.rendimiento_cargado_km_l === antes.rendimiento_cargado_km_l;
    const numeros = `${c.ejes ?? 'sin'} ejes y ${rinde(c) || 'sin'} kilómetros por litro`;
    await cierre([
      foto ? `Entendí que tu camión es un ${nombre}. ¿Es este?`
        : motivo === 'sin_red' ? `Entendí que tu camión es un ${nombre}. No pude buscar la foto.`
          : `Entendí «${nombre}», pero no encuentro ese modelo: puede que lo haya escuchado mal.`,
      mismos ? `Mantengo ${numeros}${ref.current.borrador ? ', así que el precio no cambia' : ''}.` : `Lo anotaría con ${numeros}.`,
      foto ? 'Dime «sí, es ese» o «no, es otro».' : '¿Lo anoto igual? Dime «sí, anótalo» o dime cuál es.',
    ]);
    return true;
  };

  // Cambian los ejes o el rendimiento del mismo camión: se pide el «sí» antes de guardar, sin foto.
  // Con varios camiones se nombra cuál cambia.
  const proponerNumeros = async (propuesto, c, antes, varios) => {
    const quien = varios ? nombreCamion(c) : 'tu camión';
    set({ camion: { propuesto, c, antes, quien, foto: null, motivo: 'numeros', buscando: false } });
    await cierre([
      `Entendí que ${quien} ${c.ejes ?? 'sin'} ejes y rinde ${rinde(c) || 'sin'} kilómetros por litro.`,
      '¿Lo anoto en tu perfil? Dime «sí, anótalo» o «no».',
    ]);
    return true;
  };

  const responderCamion = async (texto) => {
    const que = siNo(texto);
    if (que === 'si') return guardarCamion();
    if (pareceCamion(texto) && await proponerCamion(texto)) return undefined; // «no, es un Volvo FH»
    if (que === 'no') return descartarCamion();
    return cierre(['No te entendí.', 'Dime «sí, es ese» o «no, es otro».']);
  };

  const descartarCamion = () => {
    const antes = ref.current.camion?.antes;
    set({ camion: null });
    return cierre([`Listo, lo dejo como estaba: ${nombreCamion(antes)}.`, 'Si es otro, dime la marca y el modelo.']);
  };

  const guardarCamion = async () => {
    const k = ref.current.camion;
    const guardado = await api.guardarPerfil(k.propuesto);
    ponerPerfil(guardado);
    set({ camion: null });
    const c = k.c || focoCamion(guardado), a = ref.current, b = a.borrador;
    const anotado = k.motivo === 'numeros'
      ? `Anotado: ${k.quien} tiene ${c.ejes ?? 'sin'} ejes y rinde ${rinde(c) || 'sin'} kilómetros por litro.`
      : `Anotado: tu camión es un ${nombreCamion(c)}.`;
    if (!b) return cierre([anotado, 'Cuéntame el flete cuando quieras.']);
    const mismos = c.ejes === k.antes.ejes && c.rendimiento_cargado_km_l === k.antes.rendimiento_cargado_km_l;
    if (mismos) return cierre([anotado, `La marca no mueve el precio: siguen siendo ${plata(b.precio_cliente)}.`, '¿Algo más?']);
    // Cambiaron los ejes o el rendimiento. El backend no tiene cómo recalcular un borrador sin una
    // corrección del viaje, así que se dice tal cual: esta cotización quedó con los datos de antes.
    return cierre([
      anotado,
      `Esta cotización sigue calculada con ${k.antes.ejes ?? 'los'} ejes y ${rinde(k.antes) || 'el rendimiento'} kilómetros por litro de antes.`,
      a.aceptado || a.respuesta ? 'Los datos nuevos valen desde la próxima.' : 'Para usar los nuevos, cotiza el flete de nuevo.',
    ]);
  };

  // ---------------------------------------------------------------- primer uso
  const responderPerfil = async (texto) => {
    const pu = ref.current.primerUso;
    const r = await api.extraerPerfil(texto, pu.perfil);
    let propuesto = r.perfil;
    const faltan = r.faltantes.filter((f) => ['ejes', 'margen_pct', 'horas_manejo_dia'].includes(f));
    let supuse = false;
    if (faltan.length === 1 && faltan[0] === 'horas_manejo_dia') {
      // El diseño hace dos preguntas (camión y margen); las horas de manejo se suponen y se avisa.
      propuesto = { ...propuesto, horas_manejo_dia: HORAS_SUPUESTAS };
      faltan.length = 0;
      supuse = true;
    }
    set({ primerUso: { ...pu, perfil: propuesto } });
    if (faltan.length) return cierre([r.pregunta || '¿Cuántos ejes tiene y cuánto margen le sacas?']);
    const guardado = await api.guardarPerfil(propuesto);
    ponerPerfil(guardado);
    await habla([supuse ? `Anotado. Supuse que manejas ${HORAS_SUPUESTAS} horas al día.` : 'Anotado.'], { luego: 'pensar' });
    set({ primerUso: null });
    return crear(pu.flete);
  };

  // ---------------------------------------------------------------- tus viajes y después del viaje
  const abrirViajes = async (hablado) => {
    set({ hoja: true, ayuda: false, teclado: false });
    const viajes = await api.listarViajes();
    set({ viajes });
    if (!hablado) return undefined;
    const cerrados = viajes.filter((v) => v.estado === 'terminado');
    const ganado = cerrados.reduce((t, v) => t + (v.ganancia_real || 0), 0);
    return cierre([cerrados.length
      ? `${ganado < 0 ? `Vas ${plata(-ganado)} abajo` : `Llevas ${plata(ganado)} ganados`} en ${cerrados.length} viaje${cerrados.length > 1 ? 's' : ''} cerrado${cerrados.length > 1 ? 's' : ''}.`
      : 'Todavía no cierras ningún viaje.'], { luego: 'apagar' });
  };

  const cabecera = (v) => ({
    id: v.id,
    ruta: [v.origen, v.destino].filter(Boolean).join(' → '),
    destino: v.destino,
    fecha: fechaCorta(v.fecha),
    precio: v.precio_cliente,
  });

  const abrirViaje = async (v) => {
    if (ref.current.ocupado) return;
    callar();
    set({ hoja: false, aviso: null });
    if (v.estado === 'cliente_acepto') {
      set({ ...TARJETA_LIMPIA, modo: 'conversacion', post: { ...cabecera(v), res: null, cerrado: false } });
      mover(0);
      await habla([`¿Cómo te fue en el viaje a ${v.destino || 'ese destino'}?`, '¿Algo distinto a lo cotizado?']);
      return;
    }
    const yo = ++tarea.current;
    set({ ocupado: true, mic: 'think', modo: 'conversacion', sub: null });
    try {
      const d = await api.verViaje(v.id);
      if (d.vista === 'dashboard') {
        set({ ...TARJETA_LIMPIA, post: { ...cabecera(v), ruta: paradasDe(d.viaje).join(' → ') || cabecera(v).ruta, res: d, cerrado: true } });
      } else {
        const fuera = d.estado !== 'borrador';
        await mostrar(d, {
          asentada: true,
          aceptado: fuera ? { mensaje_cliente: null } : null,
          respuesta: d.estado === 'cliente_rechazo' ? 'rechazo' : d.estado === 'cliente_acepto' ? 'acepto' : null,
        });
      }
      set({ mic: 'off' });
    } catch (err) {
      await fallo(err);
    } finally {
      if (tarea.current === yo) set({ ocupado: false });
    }
  };

  const cerrarViaje = async (texto) => {
    const p = ref.current.post;
    const r = await api.postViaje(p.id, texto);
    set({ post: { ...p, res: r } });
    const dif = r.ganancia_real - r.ganancia_cotizada;
    const mayor = [...(r.imprevistos || [])].sort((a, b) => b.monto_clp - a.monto_clp)[0];
    const dicho = await cierre([
      r.ganancia_real < 0 ? `Perdiste ${plata(-r.ganancia_real)} en este viaje. Habías cotizado una ganancia de ${plata(r.ganancia_cotizada)}.`
        : dif < 0 ? `Ganaste ${plata(r.ganancia_real)}, ${plata(-dif)} menos de lo cotizado.`
        : dif > 0 ? `Ganaste ${plata(r.ganancia_real)}, ${plata(dif)} más de lo cotizado.`
          : `Ganaste ${plata(r.ganancia_real)}, tal como lo cotizaste.`,
      mayor && `Lo que más pesó: ${mayor.descripcion || mayor.tipo}.`,
    ], { luego: 'apagar' });
    if (!dicho) return;
    set((a) => ({ post: a.post ? { ...a.post, cerrado: true } : null, sub: null, mic: 'off' }));
    mover(0);
  };

  // No hay notificaciones push: se simula la que llegaría al terminar un viaje.
  const simularAviso = async () => {
    set({ ayuda: false });
    try {
      const viajes = await api.listarViajes();
      const v = viajes.find((x) => x.estado === 'cliente_acepto');
      if (v) set({ aviso: v, viajes });
      else set({ modo: 'conversacion', sub: 'No hay ningún viaje aceptado por un cliente todavía.' });
    } catch (err) { fallo(err); }
  };

  // ---------------------------------------------------------------- toques
  const tocar = (accion) => async () => {
    anotar('toque', { que: accion.name || 'accion', ocupado: ref.current.ocupado });
    if (ref.current.ocupado) return;
    callar();
    const yo = ++tarea.current;
    set({ ocupado: true, mic: 'think', confirmar: null }); // un toque reemplaza cualquier propuesta pendiente
    try { await accion(); } catch (err) { await fallo(err); } finally { if (tarea.current === yo) set({ ocupado: false }); }
  };
  const tocarWhatsapp = () => {
    const ventana = window.open('', '_blank'); // se abre dentro del toque para que el navegador no la bloquee
    tocar(() => mandar(ventana))();
  };
  // ---- La flota por voz: los parámetros se añaden a medida que se dicen ----
  const describirCambios = (antes, despues) => {
    const lineas = [];
    const nombreCamion = (c) => [c?.alias, c?.marca, c?.modelo].filter(Boolean).join(' · ') || 'tu camión';
    const montoTxt = (m) => (m == null ? 'sin monto' : plata(m));
    for (const c of despues.camiones) {
      const prev = antes.camiones.find((pc) => pc.id === c.id);
      if (!prev) lineas.push(`Anoté ${nombreCamion(c)}.`);
    }
    for (const c of despues.camiones) {
      const prev = antes.camiones.find((pc) => pc.id === c.id);
      if (!prev) continue;
      if (c.alias && c.alias !== prev.alias) lineas.push(`Cambié el alias de ${nombreCamion(prev)} a «${c.alias}».`);
      if (c.ejes != null && c.ejes !== prev.ejes) lineas.push(`${nombreCamion(c)}: ${c.ejes} ejes.`);
      if (c.rendimiento_cargado_km_l != null && c.rendimiento_cargado_km_l !== prev.rendimiento_cargado_km_l) lineas.push(`${nombreCamion(c)} rinde ${String(c.rendimiento_cargado_km_l).replace('.', ',')} km/l.`);
      for (const r of c.reglas) {
        const prevR = prev.reglas.find((pr) => pr.clave === r.clave);
        if (!prevR) lineas.push(`Anoté ${r.nombre}: ${montoTxt(r.monto)}.`);
        else if (r.monto !== prevR.monto) lineas.push(`${r.nombre} ahora ${montoTxt(r.monto)}.`);
        else if (r.activa_por_defecto !== prevR.activa_por_defecto) lineas.push(r.activa_por_defecto ? `Restablecí ${r.nombre} en ${nombreCamion(c)}.` : `Quité ${r.nombre} de ${nombreCamion(c)}.`);
      }
      for (const r of prev.reglas) {
        if (!c.reglas.find((cr) => cr.clave === r.clave)) lineas.push(`Quité ${r.nombre} de ${nombreCamion(c)}.`);
      }
    }
    for (const r of despues.reglas) {
      const prev = antes.reglas.find((pr) => pr.clave === r.clave);
      if (!prev) lineas.push(`Anoté ${r.nombre}: ${montoTxt(r.monto)}.`);
      else if (r.monto !== prev.monto) lineas.push(`${r.nombre} ahora ${montoTxt(r.monto)}.`);
      else if (r.activa_por_defecto !== prev.activa_por_defecto) lineas.push(r.activa_por_defecto ? `Restablecí ${r.nombre}.` : `Quité ${r.nombre}.`);
    }
    for (const r of antes.reglas) {
      if (!despues.reglas.find((dr) => dr.clave === r.clave)) lineas.push(`Quité ${r.nombre}.`);
    }
    return lineas.join(' ') || 'Anoté lo que dijiste.';
  };

  // Un camión nuevo (sin id) que quedó del todo vacío no se guarda: Cerrar cancela su creación.
  const vacioCamion = (c) =>
    !c.alias && !c.marca && !c.modelo && c.ejes == null && c.anio == null &&
    c.rendimiento_cargado_km_l == null && c.rendimiento_vacio_km_l == null &&
    c.peso_bruto_t == null && c.altura_m == null && !(c.reglas && c.reglas.length);
  // Lo mínimo para guardar un camión nuevo. Los ejes además los exige el backend (≥2).
  const faltaBasica = (c) => [
    !c.alias && 'el apodo',
    c.ejes == null && 'los ejes',
    c.rendimiento_cargado_km_l == null && 'el rendimiento',
    c.altura_m == null && 'la altura',
  ].filter(Boolean);
  const camionesParaGuardar = (propuesto) => propuesto.camiones.filter((c) => c.id != null || !vacioCamion(c));

  const guardarEdicion = async () => {
    const f = ref.current.flota;
    if (!f) return;
    const camiones = camionesParaGuardar(f.propuesto);
    if (camiones.some((c) => c.id == null && faltaBasica(c).length)) return; // nuevo sin lo mínimo: no se guarda aún
    try {
      await api.guardarPerfil({ ...f.propuesto, camiones });
    } catch {
      // La edición queda en pantalla aunque no se guarde (p. ej. ejes < 2).
    }
  };

  const cambiarCamion = (indice, campo, valor) => {
    const f = ref.current.flota;
    if (!f) return;
    const propuesta = {
      ...f.propuesto,
      camiones: f.propuesto.camiones.map((c, i) => (i === indice ? { ...c, [campo]: valor } : c)),
    };
    set({ flota: { propuesto: propuesta, ultimoCambio: null } });
  };

  const cambiarRegla = (indiceCamion, clave, campo, valor) => {
    const f = ref.current.flota;
    if (!f) return;
    const propuesta = {
      ...f.propuesto,
      camiones: f.propuesto.camiones.map((c, i) =>
        i === indiceCamion ? { ...c, reglas: c.reglas.map((r) => (r.clave === clave ? { ...r, [campo]: valor } : r)) } : c
      ),
      reglas: indiceCamion == null
        ? f.propuesto.reglas.map((r) => (r.clave === clave ? { ...r, [campo]: valor } : r))
        : f.propuesto.reglas,
    };
    set({ flota: { propuesto: propuesta, ultimoCambio: null } });
    // Discretos (tipo, activa): se guardan al instante.
    if (campo === 'tipo_calculo' || campo === 'activa_por_defecto') guardarEdicion();
  };

  const agregarCamion = () => {
    const f = ref.current.flota;
    if (!f) return;
    const propuesta = {
      ...f.propuesto,
      camiones: [...f.propuesto.camiones, {
        id: null, alias: '', marca: '', modelo: '', anio: null, ejes: null,
        rendimiento_cargado_km_l: null, rendimiento_vacio_km_l: null, peso_bruto_t: null, altura_m: null,
        es_principal: false, origenes: {}, reglas: [],
      }],
    };
    set({ flota: { propuesto: propuesta, ultimoCambio: 'Agregué un camión. Rellena sus datos.' } });
  };

  const eliminarRegla = async (regla, indiceCamion) => {
    const f = ref.current.flota;
    if (!f) return;
    const propuesta = {
      ...f.propuesto,
      camiones: f.propuesto.camiones.map((c, i) =>
        i === indiceCamion ? { ...c, reglas: c.reglas.filter((r) => r.clave !== regla.clave) } : c
      ),
      reglas: indiceCamion == null ? f.propuesto.reglas.filter((r) => r.clave !== regla.clave) : f.propuesto.reglas,
    };
    set({ flota: { propuesto: propuesta, ultimoCambio: `Quité ${regla.nombre || regla.clave}.` } });
    try {
      const guardado = await api.guardarPerfil(propuesta);
      ponerPerfil(guardado);
      set({ flota: { propuesto: guardado, ultimoCambio: `Quité ${regla.nombre || regla.clave}.` } });
    } catch {
      // La eliminación queda en pantalla; el perfil no cambió en el servidor.
    }
  };

  const abrirPerfil = () => {
    if (!perfilRef.current) {
      cierre(['Todavía no tengo tu perfil.', 'Dime tu camión y cuánto margen le sacas.']);
      return;
    }
    set({ flota: { propuesto: perfilRef.current, ultimoCambio: null }, ayuda: false });
    cierre(['¿Qué quieres cambiar en tu flota? Cuéntame: un camión, sus costos, lo que quieras.']);
  };

  const cerrarFlota = async () => {
    const f = ref.current.flota;
    if (!f) return;
    const camiones = camionesParaGuardar(f.propuesto); // se descarta el camión nuevo vacío
    const incompleto = camiones.find((c) => c.id == null && faltaBasica(c).length);
    if (incompleto) {
      set({ flota: { ...f, propuesto: { ...f.propuesto, camiones } } });
      return cierre([`Al camión nuevo le falta ${faltaBasica(incompleto).join(' y ')}.`, 'Complétalo, o bórralo si no lo vas a usar.']);
    }
    const guardado = await api.guardarPerfil({ ...f.propuesto, camiones });
    ponerPerfil(guardado);
    set({ flota: null });
    return cierre(['Listo, tu perfil quedó guardado.', 'Cuéntame el flete cuando quieras.']);
  };

  const enviarFlota = (e) => {
    e.preventDefault();
    const texto = flotaCampo.current?.value.trim();
    if (!texto) return;
    flotaCampo.current.value = '';
    anotar('escrito', { texto });
    entender(texto);
  };

  const responderFlota = async (texto) => {
    const f = ref.current.flota;
    if (!f) return;
    const que = intencion(texto);
    if (que === 'guardar') return cerrarFlota();
    // Si un cambio quedó esperando apodo, esta frase lo trae: se combina con lo pendiente y se aplica.
    const envio = f.pendiente ? `El camión "${texto}": ${f.pendiente}` : texto;
    let r;
    try {
      r = await api.extraerPerfil(envio, f.propuesto, true);
    } catch {
      return cierre(['No te entendí. Dime qué quieres cambiar en tu flota.']);
    }
    if (r.falta_camion) {
      set({ flota: { ...f, pendiente: texto } });
      return cierre([r.pregunta || '¿De qué camión? Dime su apodo.']);
    }
    const propuesta = r.perfil;
    const cambios = describirCambios(f.propuesto, propuesta);
    set({ flota: { propuesto: propuesta, ultimoCambio: cambios, pendiente: null } });
    return cierre([cambios, '¿Algo más? Dime «listo» cuando termines.']);
  };

  const tocarRespuesta = (clave) => tocar(() => (clave === 'acepto' ? responder(true) : clave === 'rechazo' ? responder(false) : pedirPrecio()))();
  const alternarDetalle = () => {
    const abierto = !ref.current.detalle;
    set({ detalle: abierto });
    if (abierto) setTimeout(() => verDesde('#more'), 520);
  };
  const enviarTexto = (e) => {
    e.preventDefault();
    const texto = campo.current.value;
    campo.current.value = '';
    anotar('escrito', { texto });
    entender(texto);
  };
  const alternarVoz = () => {
    vozRef.current = !vozRef.current;
    setVozIA(vozRef.current);
    if (!vozRef.current) callar();
  };

  const hayTarjeta = !!(s.borrador || s.primerUso?.perfil);

  return (
    <div className="wrap">
      <div className="phone">
        <div className={`screen${s.modo === 'reposo' ? ' rest' : ''}`} id="screen" data-pal={pal}>
          <PantallaInicial />
          <div className="top">
            <div className="brand">
              <Patente className="patente" titulo="Fletazo" />
            </div>
            <div>
              <button className="ib" id="trips" type="button" aria-label="Tus viajes" onClick={() => abrirViajes(false).catch(fallo)}>
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M8 6h12M8 12h12M8 18h12" /><circle cx="4" cy="6" r=".6" /><circle cx="4" cy="12" r=".6" /><circle cx="4" cy="18" r=".6" /></svg>
              </button>
              <button className="ib" id="perfil" type="button" aria-label="Perfil" aria-expanded={!!s.flota} onClick={abrirPerfil}>
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><circle cx="12" cy="8" r="4" /><path d="M4 20c0-3.6 3.6-6 8-6s8 2.4 8 6" /></svg>
              </button>
              <button className="ib" id="help" type="button" aria-label="Ayuda" aria-expanded={s.ayuda} onClick={() => set({ ayuda: !ref.current.ayuda })}>
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><circle cx="12" cy="12" r="9" /><path d="M9.6 9.3a2.5 2.5 0 0 1 4.8.9c0 1.7-2.4 2.2-2.4 3.6M12 17h.01" /></svg>
              </button>
            </div>
          </div>

          <div className={`pop${s.ayuda ? ' on' : ''}`} id="pop" role="dialog" aria-label="Ayuda" inert={!s.ayuda}>
            <p>Puedes decir, por ejemplo:</p>
            «Cotiza un flete de Santiago a Papudo»<br />«Me quedo a dormir allá»<br />«Está bien así»<br />«Mándasela al cliente»<br />«¿Cuánto he ganado?»
            <button className="op" type="button" onClick={explicarUso}>¿Cómo funciona?</button>
            <button className="op" type="button" aria-pressed={vozIA} onClick={alternarVoz}>Voz de la IA: {vozIA ? 'activada' : 'apagada'}</button>
            <button className="op" type="button" onClick={simularAviso}>Simular el aviso de fin de viaje</button>
          </div>

          <div className="stage" id="stage" ref={escenario}>
            {!s.flota && !hayTarjeta && !s.camion && (
              <div className="hello">
                <h2>¿Qué flete cotizamos?</h2>
                <p>Toca el micrófono y cuéntamelo como te salga.</p>
                <p className="ej">Por ejemplo: «Un flete de Santiago a Rancagua para mañana, con diez toneladas»</p>
              </div>
            )}
            <Subtitulo texto={s.sub} pensando={s.mic === 'think'} />
            {s.flota && <TarjetaFlota flota={s.flota} onEliminar={eliminarRegla} onCambiar={cambiarCamion} onAgregar={agregarCamion} onGuardar={guardarEdicion} onCambiarRegla={cambiarRegla} />}
            {s.flota && (
              <form className="flota-kbd" id="flota-kbd" onSubmit={enviarFlota}>
                <input id="flota-input" ref={flotaCampo} autoComplete="off" aria-label="Escribir" placeholder="Escribe: «el 3/4 rinde 8»" />
                <button type="submit">Enviar</button>
                <button type="button" className="cerrar" onClick={() => tocar(cerrarFlota)()}>Cerrar</button>
              </form>
            )}
            {s.camion && <TarjetaCamion camion={s.camion} ocupado={s.ocupado} onSi={tocar(guardarCamion)} onNo={tocar(descartarCamion)} />}
            {hayTarjeta && (
              <TarjetaCotizacion
                key={s.borrador?.id ?? 'primer-uso'}
                borrador={s.borrador} perfil={perfil} perfilNuevo={s.primerUso?.perfil}
                rev={s.rev} ajuste={s.ajuste} detalle={s.detalle} calientes={s.calientes}
                asentada={s.asentada} aceptado={s.aceptado} respuesta={s.respuesta}
                pildora={s.esperaPrecio ? 'otro_precio' : s.respuesta} ocupado={s.ocupado}
                onDetalle={alternarDetalle} onDeshacer={tocar(deshacer)} onWhatsapp={tocarWhatsapp} onRespuesta={tocarRespuesta}
              />
            )}
            {s.post && <TarjetaPostViaje key={s.post.id} post={s.post} />}
          </div>

          <form className={`kbd${s.teclado ? ' on' : ''}`} id="kbd" inert={!s.teclado} onSubmit={enviarTexto}>
            <input id="kin" ref={campo} autoComplete="off" aria-label="Escribir" placeholder="Escribe aquí" />
            <button type="submit">Enviar</button>
          </form>

          <div className="dock">
            <button className="ib" id="kb" type="button" aria-label="Escribir" onClick={() => { const abierto = !ref.current.teclado; set({ teclado: abierto }); if (abierto) setTimeout(() => campo.current?.focus(), 60); }}>
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><rect x="3" y="6" width="18" height="12" rx="2" /><path d="M7 10h.01M11 10h.01M15 10h.01M7 14h10" /></svg>
            </button>
            <Microfono ref={micRef} estado={s.mic} invitar={s.modo === 'reposo' && s.mic === 'rest'} onClick={tocarMicrofono} />
            <span style={{ width: 44 }} />
          </div>

          <button className={`notif${s.aviso ? ' on' : ''}`} id="notif" type="button" inert={!s.aviso} onClick={() => s.aviso && abrirViaje(s.aviso)}>
            <span className="ap">
              <svg viewBox="0 0 34 14" aria-hidden="true">
                <path d="M5 9 C 11 3, 15 12, 21 6 S 27 4, 29 5" fill="none" style={{ stroke: 'var(--ap-rt)' }} strokeWidth="2" strokeDasharray="1 3.5" strokeLinecap="round" />
                <circle cx="5" cy="9" r="3.2" style={{ fill: 'var(--ap)', stroke: 'var(--ap-line)' }} strokeWidth="2" />
                <circle cx="29" cy="5" r="3.6" style={{ fill: 'var(--ap-dest)' }} />
              </svg>
            </span>
            <span><small>Fletazo · ahora</small><b>¿Cómo te fue en el viaje a {s.aviso?.destino || 'tu destino'}?</b></span>
          </button>

          <div className={`scrim${s.hoja ? ' on' : ''}`} id="scrim" onClick={() => set({ hoja: false })} />
          <HojaViajes abierta={s.hoja} viajes={s.viajes} onCerrar={() => set({ hoja: false })} onAbrir={abrirViaje} />
        </div>
      </div>
    </div>
  );
}
