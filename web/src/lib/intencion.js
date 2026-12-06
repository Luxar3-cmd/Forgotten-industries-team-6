// Órdenes cerradas que se reconocen en el cliente por palabras clave. Todo lo demás es texto
// libre y va al backend (cotizar o corregir), que es quien lo entiende.

const limpiar = (s) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[¿?¡!.,;:]/g, ' ').replace(/\s+/g, ' ').trim();

const REGLAS = [
  ['viajes', /\b(mis|tus|los) viajes\b|cuanto (he|llevo) ganado|\bhistorial\b/],
  ['perfil', /\b(mi|el|la|tus|los)?\s*(perfil|flota|camiones?|mi flotilla)\b|\bgestiono (mi )?(perfil|flota|camiones)\b|\babrir (el )?perfil\b/],
  ['nuevo', /\botro flete\b|\bnuev[ao] (flete|cotizacion)\b|\bcotiza(r|me)? otr[ao]\b/],
  ['deshacer', /\bdeshaz\b|\bdeshacer\b|\bdeshace\b|vuelve atras|como estaba antes/],
  ['cliente_rechazo', /\bno (la |lo |me |nos )?acept|\brechaz|dijo que no|\bno quiso\b|\bno le sirvio\b/],
  ['cliente_acepto', /\bacept(o|aron)\b|dijo que si|\bcerramos\b|\ble sirvio\b/],
  ['otro_precio', /\botro precio\b|\bcontraoferta\b|\bme ofrecio\b|\bquedamos en\b/],
  ['mandar', /\bmandasel[ao]\b|\bmandal[ao]\b|\benvial[ao]\b|\benviasel[ao]\b|whatsapp|wasap|guasap/],
  // Cerrar solo si la frase entera es de cierre: «listo, súmale una noche» es una corrección.
  ['guardar', /^(ya |si |no )?(listo|eso es todo|eso seria( todo)?|guardal[ao]|guarda|esta bien( asi)?|asi esta bien|nada mas|dale|ok|okey|perfecto|estamos|bueno)( gracias)?$/],
];

export const MAX_PALABRAS_ORDEN = 8;

// Señales de que la frase trae un flete, aunque empiece con un saludo.
const TRAE_FLETE = /flete|cotiza|llev|carga|viaje|tonelada|\bde \w+ (a|hasta|para) \w+/;
const SALUDO = /^(hola|alo|buenas|buenos dias|buen dia|que tal|como estas|oye|hey|probando)\b/;
const AYUDA = /que puedes hacer|que sabes hacer|como funciona|como se usa|para que sirve|\bayuda\b|ayudame|que hago|que te digo|quien eres|que eres/;
// Una pregunta sobre la cotización: se explica con sus propios datos, no va a corregir.
const DUDA = /no entiendo|no entendi|no cacho|que es (eso|el|la|los|las)|que significa|por que|de donde sal|como (lo )?calcul|como llegaste|como sacaste|explica|a que te refieres|que (te |me )?falta|que necesitas|que supusiste|que no sumaste|que agregaste|que cambi|que paso|que hiciste|que anotaste|\bdetalle\b|\bdesglose\b/;

export const traeFlete = (texto) => TRAE_FLETE.test(limpiar(texto));

export function intencion(texto) {
  const t = limpiar(texto);
  if (AYUDA.test(t)) return 'ayuda';
  if (DUDA.test(t)) return 'duda';
  if (SALUDO.test(t) && !TRAE_FLETE.test(t) && t.split(' ').length <= 8) return 'saludo';
  // Las órdenes cerradas solo valen en frases cortas: en un comentario largo, «tus viajes» o «acepto»
  // aparecen de pasada y no son una orden (la bitácora tiene un comentario que abrió «Tus viajes»).
  if (t.split(' ').length > MAX_PALABRAS_ORDEN) return 'libre';
  for (const [tipo, patron] of REGLAS) if (patron.test(t)) return tipo;
  return 'libre';
}

// «todo bien», «salió tal cual»: el viaje no tuvo nada distinto a lo cotizado.
export const sinNovedad = (texto) => /^(no |nada|todo bien|sin novedad|tal cual|salio (bien|tal cual)|igual)/.test(limpiar(texto));

// Frases que hablan del camión y no del flete. Es solo un filtro barato: quien decide es el backend,
// viendo si de verdad cambió la marca o el modelo.
const MARCAS = /\b(mercedes|volvo|scania|freightliner|international|kenworth|peterbilt|mack|iveco|daf|hino|isuzu|hyundai|foton|jac|sinotruk|volkswagen|ford|chevrolet|renault|fuso|mitsubishi|shacman|faw|dongfeng|man)\b/;
const MI_CAMION = /\bcamion (es|era) (un|una|el|la)\b|\b(tengo|manejo|ando en|ando con) un (camion|tracto)\b/;
// «el camión tiene dos ejes», «rinde 3 kilómetros por litro»: los números del camión.
const NUMEROS_CAMION = /\bcamion\b.*\b(ejes?|rinde|rendimiento)\b|\b(\d+|dos|tres|cuatro|cinco|seis) ejes\b|\brinde \d/;
export function pareceCamion(texto) {
  const t = limpiar(texto);
  return !TRAE_FLETE.test(t) && (MI_CAMION.test(t) || MARCAS.test(t) || NUMEROS_CAMION.test(t));
}

// Respuesta a «¿es este?». Primero el no: «no, es ese otro» es un no.
export function siNo(texto) {
  const t = limpiar(texto);
  if (/^(no|nop|nones|para nada)\b|\bno es\b|\botro\b|equivoca|\bmal\b/.test(t)) return 'no';
  if (/^(si|sip|claro|correcto|exacto|eso|ese|este|dale|ya|ok|okey|bueno|perfecto|anotalo)\b|\bes (ese|este|el mismo)\b|\banotalo\b|\besta bien\b/.test(t)) return 'si';
  return null;
}
