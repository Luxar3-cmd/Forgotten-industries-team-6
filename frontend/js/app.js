// Pantallas del cotizador: inicio con voz, cotización (confirmación y corrección) y resultado.
// Basadas en las maquetas de docs/identidad/ (Pía). Todo el estado vive en memoria.
import * as api from './api.js';
import * as voz from './voz.js';
import * as mapa from './mapa.js';
import { USAR_MOCK } from './config.js';
import { plata, km, horas, dias, esc, costosDe, etiquetaOrigen } from './formato.js';

const raiz = document.getElementById('app');

const estado = {
  pantalla: 'inicio',
  viajes: [],
  borrador: null,      // borrador actual
  anterior: null,      // borrador antes de la última corrección
  escucha: null,       // { modo: 'pedido' | 'correccion', fase, texto, error, previo }
  aceptado: null,      // respuesta de /aceptar
  respuesta: null,     // estado tras /respuesta-cliente
};

// ---------- Piezas comunes ----------

function encabezado(derecha = '') {
  return `<div class="hd">
    <button class="marca" data-accion="inicio" aria-label="Volver al inicio">
      <img src="../docs/identidad/logo-oscuro.svg" alt="">
      <span class="wm">flete<span>x</span>ible</span>
    </button>
    ${derecha}
  </div>`;
}

function ola() {
  const alturas = [16, 28, 44, 30, 58, 36, 22, 50, 62, 34, 20, 46, 30, 18, 40, 54, 26, 14];
  return `<div class="wave" aria-hidden="true">${alturas.map((h, i) => `<i style="height:${h}px;animation-delay:${(i % 6) * 0.12}s"></i>`).join('')}</div>`;
}

function icono(nombre, extra = '') {
  return `<i class="ti ti-${nombre}" aria-hidden="true" ${extra}></i>`;
}

function rutaTexto(d) {
  return [d.origen, ...(d.paradas || []), d.destino].join(' · ');
}

const ESTADOS = {
  borrador: 'Borrador',
  aceptado: 'Enviada al cliente',
  cliente_acepto: 'El cliente aceptó',
  cliente_rechazo: 'El cliente rechazó',
  realizado: 'Realizado',
};

function pintar(html) {
  mapa.desmontar(); // el mapa de Leaflet vive fuera del HTML que se reemplaza
  raiz.innerHTML = `<main class="app">${html}</main>`;
  window.scrollTo(0, 0);
}

// ---------- Inicio ----------

async function irInicio() {
  voz.cancelar();
  Object.assign(estado, { pantalla: 'inicio', borrador: null, anterior: null, escucha: null, aceptado: null, respuesta: null });
  pintarInicio();
  try {
    estado.viajes = await api.listarViajes();
    if (estado.pantalla === 'inicio') pintarInicio();
  } catch {
    // Sin historial no pasa nada: se puede cotizar igual.
  }
}

function pintarInicio() {
  const lista = estado.viajes.map((v) => `
    <button class="trip" data-accion="abrir" data-id="${v.viaje_id}">
      <span class="ic">${icono('receipt')}</span>
      <span><span class="tr">${esc(v.origen)} a ${esc(v.destino)}</span><span class="ts" style="display:block">${esc(ESTADOS[v.estado] || v.estado)}</span></span>
      <span class="am">${plata(v.precio_cliente)}</span>
    </button>`).join('');

  pintar(`
    ${encabezado(USAR_MOCK ? '<span class="ex">Datos de ejemplo</span>' : '')}
    <h1 class="t1">¿Qué viaje cotizamos?</h1>
    <p class="sub" style="margin:-4px 0 0">Dime de dónde a dónde, la carga y para quién es.</p>
    <div class="espacio"></div>
    <button class="mic" data-accion="hablar" data-modo="pedido" aria-label="Hablar para cotizar">${icono('microphone')}</button>
    <p class="sub centro" style="margin:0">Toca y cuéntame el viaje.</p>
    <button class="link" data-accion="escribir" data-modo="pedido">Prefiero escribirlo</button>
    <div class="espacio"></div>
    ${lista ? `<div class="lbg">Cotizadas</div>${lista}` : ''}
  `);
}

// ---------- Escucha (sirve para el pedido y para corregir) ----------

function contextoCorreccion() {
  const b = estado.borrador;
  if (!b) return '';
  const filas = [
    ['Ruta', rutaTexto(b.datos)],
    ['Días', dias(b.datos.dias_viaje.valor)],
    ['Precio al cliente', plata(b.precio_cliente.valor)],
    ['Ganancia', plata(b.ganancia)],
  ];
  return `<div class="lbg">Lo que tengo ahora</div>
    <div class="res" style="opacity:.6">${filas.map(([k, v]) => `<div class="it"><span>${k}</span><b>${esc(v)}</b></div>`).join('')}</div>`;
}

function pintarEscucha() {
  const e = estado.escucha;
  const corrigiendo = e.modo === 'correccion';
  const pill = `<span class="pill">${corrigiendo ? 'Corrigiendo' : 'Viaje nuevo'}</span>`;
  let cuerpo = '';

  if (e.fase === 'escuchando') {
    cuerpo = `
      ${corrigiendo ? contextoCorreccion() : '<div class="lb">Te escucho</div>'}
      <div class="espacio"></div>
      ${ola()}
      <button class="mic escuchando" data-accion="parar" aria-label="Terminar de hablar">${icono('player-stop')}</button>
      <p class="sub centro" style="margin:0">${corrigiendo ? 'Dime qué cambiar. Puedes decir varias cosas juntas.' : 'Habla normal, yo te sigo. Toca cuando termines.'}</p>`;
  } else if (e.fase === 'procesando') {
    cuerpo = `
      <div class="espacio"></div>
      <p class="q centro">${icono('loader-2', 'class="girando"')}</p>
      <p class="q centro">${esc(e.mensaje || 'Te escuché, lo estoy anotando')}</p>
      <div class="espacio"></div>`;
  } else if (e.fase === 'confirmar') {
    cuerpo = `
      <div class="lb">Entendí esto</div>
      <div class="bub">“${esc(e.texto)}”</div>
      <div class="espacio"></div>
      <p class="q">${corrigiendo ? '¿Hago este cambio?' : '¿Lo cotizo?'}</p>
      <button class="btn btn-1" data-accion="enviar">${corrigiendo ? 'Sí, cambiar' : 'Sí, cotizar'}</button>
      <button class="btn btn-2" data-accion="hablar" data-modo="${e.modo}">${icono('microphone')}Repetir</button>`;
  } else if (e.fase === 'escribir') {
    cuerpo = `
      ${corrigiendo ? contextoCorreccion() : ''}
      <label class="lb" for="texto">${corrigiendo ? 'Qué cambio' : 'Cuéntame el viaje'}</label>
      <textarea id="texto" placeholder="${corrigiendo ? 'Son 3 días y le cobro 900 lucas' : 'Flete de Santiago a La Serena, 3 toneladas, cliente Juan'}">${esc(e.texto || '')}</textarea>
      <div class="espacio"></div>
      <button class="btn btn-1" data-accion="enviar-escrito">${corrigiendo ? 'Cambiar' : 'Cotizar'}</button>
      <button class="btn btn-2" data-accion="hablar" data-modo="${e.modo}">${icono('microphone')}Mejor lo digo</button>`;
  } else if (e.fase === 'error') {
    cuerpo = `
      <div class="erb"><div class="k">${esc(e.titulo || 'No te escuché bien')}</div>${esc(e.error)}</div>
      ${corrigiendo ? contextoCorreccion() : ''}
      <div class="espacio"></div>
      ${e.pregunta ? `<p class="q centro">${esc(e.pregunta)}</p>` : ''}
      <button class="mic" data-accion="hablar" data-modo="${e.modo}" aria-label="Hablar de nuevo">${icono('microphone')}</button>
      <button class="btn btn-2" data-accion="escribir" data-modo="${e.modo}">${icono('keyboard')}Prefiero escribirlo</button>`;
  }

  const volver = corrigiendo
    ? '<button class="link" data-accion="volver-cotizacion">Volver a la cotización</button>'
    : '<button class="link" data-accion="inicio">Cancelar</button>';
  pintar(`${encabezado(pill)}${cuerpo}${volver}`);
}

async function hablar(modo) {
  estado.pantalla = 'escucha';
  const previo = estado.escucha && estado.escucha.modo === modo ? estado.escucha.previo : '';
  estado.escucha = { modo, fase: 'escuchando', previo };
  pintarEscucha();
  try {
    await voz.empezar();
  } catch (err) {
    if (USAR_MOCK) return; // con mocks se puede seguir: el texto es de ejemplo
    errorEscucha(err.codigo === 'sin_permiso' ? 'Sin micrófono' : 'No puedo grabar', err.message);
  }
}

async function parar() {
  const e = estado.escucha;
  const audio = await voz.terminar();
  e.fase = 'procesando';
  e.mensaje = 'Te escuché, lo estoy anotando';
  pintarEscucha();
  try {
    const { texto } = await api.transcribir(audio || new Blob());
    if (!texto || !texto.trim()) {
      errorEscucha('No te escuché bien', 'No alcancé a entender nada. Prueba de nuevo, más cerca del teléfono.');
      return;
    }
    e.texto = texto.trim();
    e.fase = 'confirmar';
    pintarEscucha();
  } catch (err) {
    errorDeApi(err);
  }
}

function errorEscucha(titulo, mensaje, pregunta) {
  Object.assign(estado.escucha, { fase: 'error', titulo, error: mensaje, pregunta });
  pintarEscucha();
}

function errorDeApi(err) {
  if (err.codigo === 'sin_conexion') {
    errorEscucha('Sin conexión', 'No hay señal en este momento. Prueba de nuevo en un rato.');
  } else if (err.codigo === 'faltan_datos') {
    const falta = (err.campos || []).map((c) => (c === 'origen' ? 'de dónde sale' : c === 'destino' ? 'adónde va' : c));
    // Se guarda lo dicho para sumarlo a la próxima respuesta.
    estado.escucha.previo = [estado.escucha.previo, estado.escucha.texto].filter(Boolean).join('. ');
    errorEscucha('Me falta un dato', `Entendí el viaje, pero me falta ${falta.join(' y ')}.`, `¿${falta.length > 1 ? 'De dónde sale y adónde va' : falta[0][0].toUpperCase() + falta[0].slice(1)}?`);
  } else if (err.codigo === 'no_entendi') {
    errorEscucha('No entendí el cambio', err.message);
  } else if (err.status === 502) {
    errorEscucha('Un servicio no respondió', 'No pude calcular la ruta en este momento. Prueba de nuevo.');
  } else {
    errorEscucha('Algo no salió', err.message || 'Prueba de nuevo.');
  }
}

async function enviar(texto) {
  const e = estado.escucha;
  e.texto = texto;
  e.fase = 'procesando';
  if (e.modo === 'pedido') {
    e.mensaje = 'Busco la ruta, los peajes y el diésel';
    pintarEscucha();
    try {
      const completo = [e.previo, texto].filter(Boolean).join('. ');
      estado.borrador = await api.crearBorrador(completo);
      estado.anterior = null;
      irCotizacion();
    } catch (err) {
      errorDeApi(err);
    }
  } else {
    e.mensaje = 'Recalculando';
    pintarEscucha();
    try {
      const antes = estado.borrador;
      estado.borrador = await api.corregirBorrador(antes.viaje_id, texto);
      estado.anterior = antes;
      estado.pantalla = 'cambios';
      pintarCambios(texto);
    } catch (err) {
      errorDeApi(err);
    }
  }
}

// ---------- Cotización (confirmación del borrador) ----------

function irCotizacion() {
  estado.pantalla = 'cotizacion';
  estado.escucha = null;
  pintarCotizacion();
}

function pintarCotizacion() {
  const b = estado.borrador;
  const d = b.datos;
  const r = b.ruta;
  const entendi = [
    ['Carga', d.carga || 'Sin dato'],
    ['Cliente', d.cliente || 'Sin dato'],
    ['Viaje', d.incluye_retorno ? 'Ida y vuelta' : 'Solo ida'],
  ];
  const filasCostos = costosDe(b.costos).map(([k, nombre]) => {
    const c = b.costos[k];
    return `<div class="r"><span>${etiquetaOrigen(c.origen)}${nombre}${c.fuente ? `<small>${esc(c.fuente)}</small>` : ''}</span><b>${plata(c.valor)}</b></div>`;
  }).join('');
  const avisos = (b.avisos || []).map((a) => `<div class="aviso">${icono('alert-triangle')}<span>${esc(a)}</span></div>`).join('');
  const editable = b.estado === 'borrador';

  pintar(`
    ${encabezado(`<span class="pill">${esc(ESTADOS[b.estado] || b.estado)}</span>`)}
    <div>
      <div class="lb">Total al cliente</div>
      <div class="big">${plata(b.precio_cliente.valor)}</div>
      <p class="sub" style="margin:4px 0 0">${b.precio_cliente.origen === 'camionero' ? 'El precio que dijiste.' : 'Con tu margen sobre los costos.'}</p>
    </div>
    <div class="ganancia"><span>Ganancia estimada</span><span class="g ${b.ganancia < 0 ? 'neg' : ''}">${b.ganancia < 0 ? '' : '+ '}${plata(b.ganancia)}</span></div>
    ${avisos}

    <div class="lbg">Entendí esto</div>
    <div class="res">${entendi.map(([k, v]) => `<div class="it"><span>${k}</span><b>${esc(v)}</b></div>`).join('')}</div>

    <div class="ruta">
      <div class="mapa-caja">
        <div class="mapa" id="mapa"></div>
        <button class="mapa-boton" id="mapa-boton" type="button" aria-controls="mapa" aria-expanded="false" aria-label="Ver la ruta en el mapa grande" hidden></button>
      </div>
      <div class="ruta-pie">
        <div class="ruta-t">${[d.origen, ...(d.paradas || []), d.destino].map(esc).join(' → ')}</div>
        <div class="ruta-m">${km(r.distancia_km)} · ${horas(r.duracion_h)} de ida · ${etiquetaOrigen(d.dias_viaje.origen)}${dias(d.dias_viaje.valor)}</div>
      </div>
    </div>
    ${r.link_google_maps ? `<a class="btn btn-2" href="${esc(r.link_google_maps)}" target="_blank" rel="noopener">${icono('map-2')}Abrir en Google Maps</a>` : ''}

    <div class="card">
      <div class="lbp" style="margin-bottom:2px">Tus costos en este viaje</div>
      ${filasCostos}
      <div class="r total"><span>Costo total</span><b>${plata(b.costo_total)}</b></div>
    </div>
    <p class="sub" style="margin:-6px 0 0">El desglose es solo para ti. Al cliente le llega el total.</p>

    ${editable ? `
      <div class="espacio"></div>
      <button class="btn btn-1" data-accion="aceptar">Fletar</button>
      <button class="btn btn-2" data-accion="hablar" data-modo="correccion">${icono('microphone')}Corregir hablando</button>
      <button class="link" data-accion="escribir" data-modo="correccion">Corregir escribiendo</button>
    ` : '<button class="btn btn-2" data-accion="inicio">Volver</button>'}
  `);
  mapa.montar(document.getElementById('mapa'), r, d, { ejemplo: USAR_MOCK, boton: document.getElementById('mapa-boton') });
}

// ---------- Lo que cambió con la corrección ----------

function cambios(antes, despues) {
  const lista = [];
  const agregar = (k, a, b) => { if (a !== b) lista.push([k, a, b]); };
  agregar('Destino', antes.datos.destino, despues.datos.destino);
  agregar('Carga', antes.datos.carga || 'Sin dato', despues.datos.carga || 'Sin dato');
  agregar('Viaje', antes.datos.incluye_retorno ? 'Ida y vuelta' : 'Solo ida', despues.datos.incluye_retorno ? 'Ida y vuelta' : 'Solo ida');
  agregar('Días', dias(antes.datos.dias_viaje.valor), dias(despues.datos.dias_viaje.valor));
  costosDe({ ...antes.costos, ...despues.costos }).forEach(([k, nombre]) => {
    agregar(nombre, plata(antes.costos[k] ? antes.costos[k].valor : 0), plata(despues.costos[k] ? despues.costos[k].valor : 0));
  });
  agregar('Precio al cliente', plata(antes.precio_cliente.valor), plata(despues.precio_cliente.valor));
  return lista;
}

function pintarCambios(texto) {
  const a = estado.anterior;
  const b = estado.borrador;
  const lista = cambios(a, b);
  const filas = lista.length
    ? lista.map(([k, x, y]) => `<div class="row"><div class="k">${esc(k)}</div><div class="ba"><span class="old">${esc(x)}</span>${icono('arrow-right')}<span class="new">${esc(y)}</span></div></div>`).join('')
    : '<div class="row">No cambió nada.</div>';
  const efecto = a.precio_cliente.valor === b.precio_cliente.valor && a.ganancia === b.ganancia
    ? 'No cambia el total ni tu ganancia.'
    : `El total pasa de <b>${plata(a.precio_cliente.valor)}</b> a <b>${plata(b.precio_cliente.valor)}</b>. Tu ganancia pasa de <b>${plata(a.ganancia)}</b> a <b>${plata(b.ganancia)}</b>.`;

  pintar(`
    ${encabezado('<span class="pill">Corrigiendo</span>')}
    <div class="bub">“${esc(texto)}”</div>
    <div class="lbp">Entendí este cambio</div>
    <div class="chg">${filas}</div>
    <div class="aviso">${icono('calculator')}<span>${efecto}</span></div>
    ${(b.avisos || []).filter((x) => !x.startsWith('Datos de ejemplo')).map((x) => `<div class="aviso">${icono('alert-triangle')}<span>${esc(x)}</span></div>`).join('')}
    <div class="espacio"></div>
    <p class="q">¿Quedó bien?</p>
    <button class="btn btn-1" data-accion="volver-cotizacion">Sí, está bien</button>
    <button class="btn btn-2" data-accion="hablar" data-modo="correccion">${icono('microphone')}Corregir otra vez</button>
  `);
}

// ---------- Resultado ----------

async function aceptar() {
  const b = estado.borrador;
  try {
    estado.aceptado = await api.aceptarBorrador(b.viaje_id);
    estado.borrador = { ...b, estado: estado.aceptado.estado };
    estado.respuesta = null;
    estado.pantalla = 'resultado';
    pintarResultado();
  } catch (err) {
    alertaEnPantalla(err.message || 'No pude cerrar la cotización. Prueba de nuevo.');
  }
}

function alertaEnPantalla(texto) {
  const aviso = document.createElement('div');
  aviso.className = 'aviso';
  aviso.setAttribute('role', 'alert');
  aviso.innerHTML = `${icono('alert-triangle')}<span>${esc(texto)}</span>`;
  raiz.querySelector('.app').prepend(aviso);
}

function pintarResultado() {
  const b = estado.borrador;
  const ac = estado.aceptado;
  const mensaje = ac ? ac.mensaje_cliente : `${rutaTexto(b.datos)}: ${plata(b.precio_cliente.valor)}.`;
  const respondido = estado.respuesta || (['cliente_acepto', 'cliente_rechazo'].includes(b.estado) ? b.estado : null);

  let final;
  if (respondido === 'cliente_acepto') {
    final = `<div class="aviso">${icono('circle-check')}<span>Anotado: el cliente aceptó. Después del viaje me cuentas los imprevistos y vemos tu ganancia real.</span></div>`;
  } else if (respondido === 'cliente_rechazo') {
    final = `<div class="aviso">${icono('info-circle')}<span>Anotado: el cliente no aceptó. Queda en tu historial.</span></div>`;
  } else {
    final = `
      <p class="q">¿Qué dijo el cliente?</p>
      <div class="fila">
        <button class="btn btn-1" data-accion="cliente" data-acepto="1">Aceptó</button>
        <button class="btn btn-2" data-accion="cliente" data-acepto="0">No aceptó</button>
      </div>`;
  }

  pintar(`
    ${encabezado(`<span class="pill">${esc(ESTADOS[respondido || b.estado] || '')}</span>`)}
    <div class="sign"><span>${esc(b.datos.origen)}</span><span class="ln"></span><span class="dest">${esc(b.datos.destino)}</span></div>
    <div>
      <div class="lb">Total al cliente</div>
      <div class="big">${plata(b.precio_cliente.valor)}</div>
    </div>
    <div class="ganancia"><span>Tu ganancia estimada</span><span class="g ${b.ganancia < 0 ? 'neg' : ''}">${b.ganancia < 0 ? '' : '+ '}${plata(b.ganancia)}</span></div>

    <div class="lbg">Mensaje para el cliente</div>
    <div class="msg">${esc(mensaje)}</div>
    <a class="btn btn-1" href="https://wa.me/?text=${encodeURIComponent(mensaje)}" target="_blank" rel="noopener">${icono('brand-whatsapp')}Enviar por WhatsApp</a>
    ${b.ruta && b.ruta.link_google_maps ? `<a class="btn btn-2" href="${esc(b.ruta.link_google_maps)}" target="_blank" rel="noopener">${icono('map-2')}Abrir la ruta en Google Maps</a>` : ''}
    ${ac ? `<p class="sub centro" style="margin:0">${ac.cotizaciones_gratis_restantes > 0 ? `Te quedan ${ac.cotizaciones_gratis_restantes} cotizaciones gratis.` : 'Usaste tus 3 cotizaciones gratis.'}</p>` : ''}

    <div class="espacio"></div>
    ${final}
    <button class="link" data-accion="inicio">Nueva cotización</button>
  `);
}

async function responderCliente(acepto) {
  try {
    const r = await api.respuestaCliente(estado.borrador.viaje_id, acepto);
    estado.respuesta = r.estado;
    estado.borrador = { ...estado.borrador, estado: r.estado };
    pintarResultado();
  } catch (err) {
    alertaEnPantalla(err.message || 'No pude guardar la respuesta.');
  }
}

async function abrirViaje(id) {
  try {
    const v = await api.obtenerViaje(id);
    estado.borrador = v;
    estado.aceptado = null;
    estado.respuesta = null;
    if (v.estado === 'borrador') irCotizacion();
    else { estado.pantalla = 'resultado'; pintarResultado(); }
  } catch (err) {
    alertaEnPantalla(err.message || 'No pude abrir ese viaje.');
  }
}

// ---------- Eventos ----------

raiz.addEventListener('click', (ev) => {
  const el = ev.target.closest('[data-accion]');
  if (!el) return;
  const accion = el.dataset.accion;
  if (accion === 'inicio') irInicio();
  else if (accion === 'hablar') hablar(el.dataset.modo);
  else if (accion === 'parar') parar();
  else if (accion === 'escribir') {
    voz.cancelar();
    estado.pantalla = 'escucha';
    const previo = estado.escucha && estado.escucha.modo === el.dataset.modo ? estado.escucha.previo : '';
    estado.escucha = { modo: el.dataset.modo, fase: 'escribir', previo };
    pintarEscucha();
    raiz.querySelector('textarea')?.focus();
  } else if (accion === 'enviar') enviar(estado.escucha.texto);
  else if (accion === 'enviar-escrito') {
    const texto = raiz.querySelector('textarea').value.trim();
    if (texto) enviar(texto);
  } else if (accion === 'volver-cotizacion') { voz.cancelar(); irCotizacion(); }
  else if (accion === 'aceptar') aceptar();
  else if (accion === 'cliente') responderCliente(el.dataset.acepto === '1');
  else if (accion === 'abrir') abrirViaje(el.dataset.id);
});

irInicio();
