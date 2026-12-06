// Micrófono: graba una frase y la corta sola cuando el camionero deja de hablar.
// Solo graba; la transcripción la hace el backend (Voxtral), que es quien tiene la clave.
// La grabación viene de frontend/js/voz.js; aquí se le suma el nivel de la voz y el corte por silencio.

let flujo = null;      // MediaStream abierto mientras dura la conversación
let contexto = null;   // AudioContext para medir el nivel
let analizador = null;
let muestras = null;

export const hayMicrofono = () =>
  !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder);

function error(codigo, mensaje) {
  const e = new Error(mensaje);
  e.codigo = codigo;
  return e;
}

// Pide el permiso y deja el micrófono abierto. Lanza un error con .codigo 'sin_permiso' o 'sin_microfono'.
export async function abrirMicrofono() {
  if (flujo && flujo.active) {
    if (contexto.state === 'suspended') await contexto.resume();
    return;
  }
  if (!hayMicrofono()) throw error('sin_microfono', 'Este navegador no deja grabar audio.');
  try {
    flujo = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
  } catch (err) {
    throw error(err && err.name === 'NotFoundError' ? 'sin_microfono' : 'sin_permiso', 'No puedo usar el micrófono.');
  }
  contexto = new (window.AudioContext || window.webkitAudioContext)();
  analizador = contexto.createAnalyser();
  analizador.fftSize = 1024;
  muestras = new Float32Array(analizador.fftSize);
  contexto.createMediaStreamSource(flujo).connect(analizador);
}

export function cerrarMicrofono() {
  if (flujo) flujo.getTracks().forEach((t) => t.stop());
  if (contexto) contexto.close().catch(() => {});
  flujo = contexto = analizador = muestras = null;
}

// Volumen del momento (RMS de la onda), sin escalar.
function volumen() {
  analizador.getFloatTimeDomainData(muestras);
  let suma = 0;
  for (let i = 0; i < muestras.length; i++) suma += muestras[i] * muestras[i];
  return Math.sqrt(suma / muestras.length);
}

function tipoSoportado() {
  const tipos = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4'];
  return tipos.find((t) => MediaRecorder.isTypeSupported(t)) || '';
}

const PASO = 50;         // ms entre mediciones
const UMBRAL = 0.02;     // volumen mínimo para contar como voz
const SOBRE_RUIDO = 3;   // ...y además debe triplicar el ruido de fondo

// Escucha una frase. Requiere abrirMicrofono() antes.
//   onNivel(0..1): para dibujar el halo.   onVoz(): la primera vez que detecta voz.
//   silencioMs: silencio que da la frase por terminada.   esperaMs: cuánto espera a que alguien hable.
// Devuelve { promesa, terminar, cancelar }. La promesa entrega el audio (Blob) o null si nadie habló.
export function escuchar({ onNivel, onVoz, silencioMs = 1500, esperaMs = 9000, maxMs = 60000 } = {}) {
  const pedazos = [];
  const tipo = tipoSoportado();
  const grabador = new MediaRecorder(flujo, tipo ? { mimeType: tipo } : undefined);
  grabador.ondataavailable = (ev) => { if (ev.data && ev.data.size) pedazos.push(ev.data); };

  let huboVoz = false, enviar = false, cerrado = false;
  let seguidos = 0, callado = 0, total = 0, ruido = 0.005, suave = 0;
  let resolver;
  const promesa = new Promise((r) => { resolver = r; });

  const cerrar = (mandar) => {
    if (cerrado) return;
    cerrado = true;
    enviar = mandar;
    clearInterval(reloj);
    if (onNivel) onNivel(0);
    if (grabador.state !== 'inactive') grabador.stop(); else resolver(null);
  };
  grabador.onstop = () => {
    resolver(enviar && pedazos.length ? new Blob(pedazos, { type: grabador.mimeType || 'audio/webm' }) : null);
  };

  const reloj = setInterval(() => {
    total += PASO;
    const v = volumen();
    const esVoz = v > Math.max(UMBRAL, ruido * SOBRE_RUIDO);
    if (!esVoz) ruido += (v - ruido) * 0.05; // el ruido de fondo se aprende de los ratos sin voz
    suave += (Math.min(1, v * 9) - suave) * 0.35;
    if (onNivel) onNivel(suave);

    if (esVoz) {
      callado = 0;
      seguidos += PASO;
      if (!huboVoz && seguidos >= 150) { huboVoz = true; if (onVoz) onVoz(); }
    } else {
      seguidos = 0;
      callado += PASO;
    }
    if (huboVoz && callado >= silencioMs) cerrar(true);
    else if (!huboVoz && total >= esperaMs) cerrar(false);
    else if (total >= maxMs) cerrar(huboVoz);
  }, PASO);

  grabador.start();
  return {
    promesa,
    terminar: () => cerrar(true),    // el camionero tocó el micrófono: se manda lo que haya
    cancelar: () => cerrar(false),
    get huboVoz() { return huboVoz; },
  };
}
