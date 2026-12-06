// Foto de referencia de un camión, buscada en Wikimedia Commons (pública, sin clave). Solo se
// devuelve si el título del archivo nombra la marca y el modelo: ante un modelo que no existe,
// es mejor no mostrar nada que mostrar otro camión.

const API = 'https://commons.wikimedia.org/w/api.php';
const plano = (s) => (s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const sinEtiquetas = (html) => (html || '').replace(/<[^>]*>/g, '').replace(/&amp;/g, '&').replace(/\s+/g, ' ').trim();

// «FH» calza con «Volvo FH16» pero no con «FHX»; «H40» no calza con «H400».
function patronModelo(modelo) {
  const partes = plano(modelo).split(/[^a-z0-9]+/).filter(Boolean);
  if (!partes.length) return null;
  const fin = /\d$/.test(partes.at(-1)) ? '(?![0-9])' : '(?![a-z])';
  return new RegExp(`(?<![a-z0-9])${partes.join('[^a-z0-9]*')}${fin}`);
}

// Devuelve { foto: { url, autor, licencia, pagina } | null, motivo: null | 'desconocido' | 'sin_red' }.
export async function fotoCamion(marca, modelo, { esperaMs = 5000 } = {}) {
  const marcaClave = plano(marca).split(/[^a-z0-9]+/).find((p) => p.length >= 3); // «mercedes» de «Mercedes-Benz»
  const modeloClave = patronModelo(modelo);
  if (!marcaClave && !modeloClave) return { foto: null, motivo: 'desconocido' };

  const consulta = new URLSearchParams({
    action: 'query', format: 'json', origin: '*',
    generator: 'search', gsrnamespace: '6', gsrlimit: '15',
    gsrsearch: `${[marca, modelo].filter(Boolean).join(' ')} truck`,
    prop: 'imageinfo', iiprop: 'url|extmetadata|mime', iiurlwidth: '640',
  });
  const corte = new AbortController();
  const reloj = setTimeout(() => corte.abort(), esperaMs);
  try {
    const r = await fetch(`${API}?${consulta}`, { signal: corte.signal });
    if (!r.ok) return { foto: null, motivo: 'sin_red' };
    const paginas = Object.values((await r.json()).query?.pages || {}).sort((a, b) => a.index - b.index);
    const p = paginas.find((x) => {
      const titulo = plano(x.title), i = x.imageinfo?.[0];
      return i?.thumburl && /jpeg|png/.test(i.mime || '')
        && (!marcaClave || titulo.includes(marcaClave)) && (!modeloClave || modeloClave.test(titulo));
    });
    if (!p) return { foto: null, motivo: 'desconocido' };
    const i = p.imageinfo[0], m = i.extmetadata || {};
    return {
      foto: {
        url: i.thumburl,
        autor: sinEtiquetas(m.Artist?.value).slice(0, 40),
        licencia: sinEtiquetas(m.LicenseShortName?.value),
        pagina: i.descriptionurl,
      },
      motivo: null,
    };
  } catch {
    return { foto: null, motivo: 'sin_red' };
  } finally {
    clearTimeout(reloj);
  }
}
