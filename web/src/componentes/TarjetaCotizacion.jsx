import { useEffect, useState } from 'react';
import Monto from './Monto.jsx';
import MapaRuta from './MapaRuta.jsx';
import { plata, km, dias, noches, pct, fechaCorta, paradasDe } from '../lib/formato.js';
import { focoCamion } from '../lib/flota.js';

// Una fila que aparece sola: la altura crece de 0 a su tamaño (clase .rv del diseño).
export function Fila({ r, p, on, children }) {
  return (
    <div className={`rv${on ? ' on' : ''}`} data-r={r} data-p={p}>
      <div>{children}</div>
    </div>
  );
}

// Hace entrar la tarjeta con su transición: se monta apagada y se enciende al cuadro siguiente.
export function useEntrada() {
  const [on, setOn] = useState(false);
  useEffect(() => {
    const id = requestAnimationFrame(() => requestAnimationFrame(() => setOn(true)));
    return () => cancelAnimationFrame(id);
  }, []);
  return on;
}

const SUPUESTO = new Set(['tipico', 'estimado']);

// Las líneas del detalle: diésel, peajes y cada regla de costo que sumó algo.
export function lineasDe(b) {
  const lineas = [];
  const c = b.combustible;
  if (c?.monto) {
    lineas.push({
      clave: 'combustible', nombre: 'Diésel', monto: c.monto,
      formula: `${String(c.litros).replace('.', ',')} litros × ${plata(c.precio_diesel_clp)}`,
      nota: SUPUESTO.has(c.origen) ? 'precio estimado' : null,
    });
  }
  const p = b.peajes;
  if (p?.monto) {
    const estimados = (p.detalle || []).filter((d) => d.origen === 'estimado').length;
    lineas.push({
      clave: 'peajes', nombre: 'Peajes y TAG', monto: p.monto,
      formula: `${(p.detalle || []).length} peajes en la ruta`,
      nota: estimados ? `${estimados} estimado${estimados > 1 ? 's' : ''}` : null,
    });
  }
  for (const l of b.lineas || []) {
    if (!l.monto) continue;
    lineas.push({ clave: l.clave, nombre: l.nombre, monto: l.monto, formula: l.formula, nota: l.origen === 'tipico' ? 'valor típico' : l.origen === 'estimado' ? 'supuesto' : null });
  }
  return lineas;
}

export function metaDe(b, perfil) {
  const cam = focoCamion(perfil);
  const camion = cam && (cam.marca || cam.modelo) ? `${[cam.marca, cam.modelo].filter(Boolean).join(' ')}${cam.ejes ? `, ${cam.ejes} ejes` : ''}` : null;
  const v = b.viaje || {};
  const carga = [v.carga_descripcion, v.peso_t ? `${String(v.peso_t).replace('.', ',')} t` : null].filter(Boolean).join(', ');
  return [
    fechaCorta(v.fecha),
    carga || null,
    camion,
    b.precio_origen === 'dictado' ? 'precio fijado por ti' : b.margen_pct != null ? `margen ${pct(b.margen_pct)}` : null,
    b.noches ? noches(b.noches) : null,
  ].filter(Boolean).join(' · ');
}

const PILDORAS = [['acepto', 'Aceptó'], ['otro_precio', 'Otro precio'], ['rechazo', 'No aceptó']];

export default function TarjetaCotizacion({
  borrador: b, perfil, perfilNuevo, rev, ajuste, detalle, calientes, asentada, aceptado, respuesta, pildora, ocupado,
  onDetalle, onDeshacer, onWhatsapp, onRespuesta,
}) {
  const on = useEntrada();
  const calculado = !!(b && rev.total);
  const paradas = b ? paradasDe(b.viaje) : [];
  const lineas = b ? lineasDe(b) : [];
  const cam = focoCamion(perfilNuevo);
  const cerrada = !!respuesta;
  const mensaje = aceptado?.mensaje_cliente;

  return (
    <section className={`card${on ? ' on' : ''}${asentada ? ' settled' : ''}`} id="card" aria-label="Cotización">
      <Fila r="saved" on={asentada}>
        <div className="in saved">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"><path pathLength="1" d="M5 12l5 5L20 7" /></svg>
          {respuesta === 'acepto' ? 'El cliente aceptó' : respuesta === 'rechazo' ? 'El cliente no aceptó' : 'Guardada'}
        </div>
      </Fila>

      <Fila r="route" on={!!(b && rev.ruta)}>
        <div className="in route" id="stops">
          {paradas.map((p, i) => (
            <span key={`${p}-${i}`}>
              {i > 0 && <span className="arr stp">→</span>}
              <span className="stp">{p}</span>
            </span>
          ))}
        </div>
      </Fila>

      {/* Primer uso: lo que se va sabiendo del camión, antes de poder calcular. */}
      <Fila r="camion" on={!b && !!(cam && (cam.marca || cam.modelo || cam.ejes))}>
        <div className="in kv">
          <span>Camión</span>
          <b>
            {[cam?.marca, cam?.modelo].filter(Boolean).join(' ') || 'Tu camión'}{cam?.ejes ? `, ${cam.ejes} ejes` : ''}
            {cam?.rendimiento_cargado_km_l && cam?.origenes?.rendimiento_cargado_km_l?.origen === 'tipico' && (
              <><br /><span className="mk">rinde ~{String(cam.rendimiento_cargado_km_l).replace('.', ',')} km/l, típico</span></>
            )}
          </b>
        </div>
      </Fila>
      <Fila r="margen" on={!b && perfilNuevo?.margen_pct != null}>
        <div className="in kv"><span>Tu margen</span><b>{perfilNuevo?.margen_pct != null ? pct(perfilNuevo.margen_pct) : ''}</b></div>
      </Fila>

      <Fila r="meta" on={!!(b && rev.meta)}>
        <div className="in meta" id="meta">{b ? metaDe(b, perfil) : ''}</div>
      </Fila>

      <Fila r="map" on={!!(b && rev.mapa)}>
        <div className="in">
          {b && <MapaRuta geojson={b.ruta?.geojson} visible={!!rev.mapa} origen={b.viaje?.origen} destino={b.viaje?.destino} distanciaKm={b.ruta?.distancia_km} />}
          <div className="km" id="km">{b ? `${km(b.ruta?.distancia_km)} · ${dias(b.dias_viaje || 1)}` : ''}</div>
        </div>
      </Fila>

      <Fila r="total" on={calculado}>
        <div className="in">
          <div className="lab">Para el cliente</div>
          {calculado && <Monto className="tot" id="tot" style={{ display: 'block' }} valor={b.precio_cliente} formato={plata} />}
          <div className="gan">Te quedan {calculado && <b><Monto id="gan" valor={b.ganancia_cotizada} formato={plata} /></b>}</div>
          <div className={`delta${ajuste ? ' on' : ''}`} id="delta" inert={!ajuste}>
            <div>
              <div className="dr">
                <span id="dtxt">{ajuste?.texto}</span>
                {ajuste?.deshacer && <button type="button" id="undo" onClick={onDeshacer} disabled={ocupado}>Deshacer</button>}
              </div>
            </div>
          </div>
        </div>
      </Fila>

      <Fila r="det" on={!!(b && rev.det)}>
        <div className="in" style={{ paddingBottom: 0 }}>
          <button className="more" id="more" type="button" aria-expanded={detalle} onClick={onDetalle}>
            Ver detalle
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M6 9l6 6 6-6" /></svg>
          </button>
          <div className={`rv${detalle ? ' on' : ''}`} id="detail" inert={!detalle}>
            <div>
              <div id="lines">
                {lineas.map((l) => (
                  <div key={l.clave} className={`dl${calientes.includes(l.clave) ? ' hot' : ''}`}>
                    <div>
                      <b>{l.nombre}</b>
                      <small>{l.formula}</small>
                      {l.nota && <span className="mk" style={{ alignSelf: 'flex-start', marginTop: 4 }}>{l.nota}</span>}
                    </div>
                    <span className="v">{plata(l.monto)}</span>
                  </div>
                ))}
                {b && (
                  <>
                    <div className="dl sum"><span>Costo del viaje</span><span className="v">{plata(b.costo_total)}</span></div>
                    <div className="dl sum">
                      <span>{b.precio_origen === 'dictado' ? 'Lo que te queda con ese precio' : `Tu margen, ${pct(b.margen_pct)}`}</span>
                      <span className="v">{b.ganancia_cotizada < 0 ? '− ' : '+ '}{plata(Math.abs(b.ganancia_cotizada))}</span>
                    </div>
                    {b.avisos?.length > 0 && (
                      <ul className="avisos" aria-label="Avisos">
                        {b.avisos.map((a) => <li key={a}>{a}</li>)}
                      </ul>
                    )}
                  </>
                )}
              </div>
            </div>
          </div>
        </div>
      </Fila>

      <Fila r="cli" on={!!(b && rev.cli)}>
        <div className="in" style={{ borderTop: '1px solid var(--line)' }}>
          {mensaje ? (
            <a className="wa" id="wa" href={`https://wa.me/?text=${encodeURIComponent(mensaje)}`} target="_blank" rel="noopener noreferrer">
              <IconoWhatsapp />Mandar por WhatsApp
            </a>
          ) : (
            <button className="wa" id="wa" type="button" onClick={onWhatsapp} disabled={ocupado || !!aceptado} aria-disabled={ocupado || !!aceptado}>
              <IconoWhatsapp />Mandar por WhatsApp
            </button>
          )}
          <div className="ask">¿Qué respondió el cliente?</div>
          <div className="seg" role="group" aria-label="Respuesta del cliente">
            {PILDORAS.map(([clave, texto]) => (
              <button key={clave} className="pill" type="button" aria-pressed={pildora === clave} disabled={ocupado || cerrada} onClick={() => onRespuesta(clave)}>
                {texto}
              </button>
            ))}
          </div>
        </div>
      </Fila>
    </section>
  );
}

function IconoWhatsapp() {
  return <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinejoin="round" aria-hidden="true"><path d="M4 20l1.5-4A8 8 0 1 1 9 19.5z" /></svg>;
}
