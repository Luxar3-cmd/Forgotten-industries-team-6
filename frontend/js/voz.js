// Grabación de audio con MediaRecorder. Solo graba: la transcripción la hace el backend
// (Voxtral), para no exponer la clave de Mistral en el navegador.

let grabador = null;
let pedazos = [];
let flujo = null;

export function hayMicrofono() {
  return !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder);
}

function tipoSoportado() {
  const tipos = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4'];
  return tipos.find((t) => MediaRecorder.isTypeSupported(t)) || '';
}

// Empieza a grabar. Lanza un error con .codigo = 'sin_permiso' o 'sin_microfono'.
export async function empezar() {
  if (!hayMicrofono()) {
    const e = new Error('Este navegador no deja grabar audio.');
    e.codigo = 'sin_microfono';
    throw e;
  }
  try {
    flujo = await navigator.mediaDevices.getUserMedia({ audio: true });
  } catch (err) {
    const e = new Error('No tengo permiso para usar el micrófono.');
    e.codigo = err && err.name === 'NotFoundError' ? 'sin_microfono' : 'sin_permiso';
    throw e;
  }
  pedazos = [];
  const tipo = tipoSoportado();
  grabador = new MediaRecorder(flujo, tipo ? { mimeType: tipo } : undefined);
  grabador.ondataavailable = (ev) => { if (ev.data && ev.data.size) pedazos.push(ev.data); };
  grabador.start();
}

// Termina la grabación y devuelve el audio como Blob.
export function terminar() {
  return new Promise((resolve) => {
    if (!grabador || grabador.state === 'inactive') { resolve(null); return; }
    grabador.onstop = () => {
      const blob = new Blob(pedazos, { type: grabador.mimeType || 'audio/webm' });
      flujo.getTracks().forEach((t) => t.stop());
      grabador = null;
      resolve(blob);
    };
    grabador.stop();
  });
}

export function cancelar() {
  if (grabador && grabador.state !== 'inactive') grabador.stop();
  if (flujo) flujo.getTracks().forEach((t) => t.stop());
  grabador = null;
}
