// La voz de la IA. Dice las frases una por una: primero intenta con la voz del backend
// (ElevenLabs, POST /voz/hablar) y, si no está, con la voz del navegador. Se puede cortar.

import { hablar as pedirAudio } from './api.js';
import { paraVoz } from './formato.js';

let actual = null;            // la locución en curso: { cancelar }
const audios = new Map();     // texto -> promesa de URL (o null)

const hayVozNavegador = () => 'speechSynthesis' in window;

function vozEspanol() {
  try {
    const voces = speechSynthesis.getVoices();
    return voces.find((v) => /^es[-_](CL|419|US|MX|AR)/i.test(v.lang)) || voces.find((v) => /^es/i.test(v.lang)) || null;
  } catch { return null; }
}

const palabras = (t) => t.split(/\s+/).length;

function audioDe(texto) {
  if (!audios.has(texto)) audios.set(texto, pedirAudio(texto));
  return audios.get(texto);
}

export function callar() {
  if (actual) actual.cancelar();
}

export const hablando = () => !!actual;

// lineas: textos, o { t: lo que se muestra, v: lo que se dice }.
// onLinea(texto, i) avisa qué frase toca, para el subtítulo. conVoz=false solo muestra, con pausas de lectura.
// Devuelve una promesa: true si terminó de hablar, false si la cortaron.
export function decir(lineas, { onLinea, conVoz = true } = {}) {
  callar();
  let cortado = false;
  let soltar = null;          // termina la espera en curso
  let audio = null;
  let terminar;
  const promesa = new Promise((r) => { terminar = r; });
  const yo = {
    cancelar() {
      if (cortado) return;
      cortado = true;
      if (audio) audio.pause();
      try { if (hayVozNavegador()) speechSynthesis.cancel(); } catch { /* sin voz */ }
      if (soltar) soltar();
      if (actual === yo) actual = null;
      terminar(false);
    },
  };
  actual = yo;

  const esperar = (ms) => new Promise((r) => { const id = setTimeout(r, ms); soltar = () => { clearTimeout(id); r(); }; });

  const sonar = (url) => new Promise((r) => {
    audio = new Audio(url);
    soltar = () => r(true);
    audio.onended = () => r(true);
    audio.onerror = () => r(false);
    audio.play().catch(() => r(false));
  });

  const navegador = (texto) => new Promise((r) => {
    if (!hayVozNavegador()) { r(false); return; }
    let listo = false;
    const fin = (ok) => { if (!listo) { listo = true; clearTimeout(tope); r(ok); } };
    // Si el navegador no avisa que terminó (pasa en algunos teléfonos), se sigue igual.
    const tope = setTimeout(() => fin(true), palabras(texto) * 650 + 3000);
    soltar = () => fin(true);
    try {
      const u = new SpeechSynthesisUtterance(texto);
      u.lang = 'es-CL';
      const v = vozEspanol();
      if (v) u.voice = v;
      u.rate = 1.05;
      u.onend = () => fin(true);
      u.onerror = () => fin(false);
      speechSynthesis.speak(u);
    } catch { fin(false); }
  });

  // Se piden todos los audios de una vez para que no haya silencio entre frases.
  const textos = lineas.map((l) => (typeof l === 'string' ? { t: l, v: l } : { t: l.t, v: l.v || l.t }));
  if (conVoz) textos.forEach((l) => audioDe(l.v));

  (async () => {
    for (let i = 0; i < textos.length; i++) {
      if (cortado) return;
      const { t, v } = textos[i];
      if (onLinea) onLinea(t, i);
      let dicho = false;
      if (conVoz) {
        const url = await audioDe(v);
        if (cortado) return;
        if (url) dicho = await sonar(url);
        if (cortado) return;
        if (!dicho) { audios.delete(v); dicho = await navegador(paraVoz(v)); }
        if (cortado) return;
      }
      if (!dicho) await esperar(palabras(t) * 260 + 700);
    }
    if (cortado) return;
    if (actual === yo) actual = null;
    terminar(true);
  })();

  return promesa;
}
