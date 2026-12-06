import { useState } from 'react';
import { plata, conSigno, fechaCorta } from '../lib/formato.js';

const ESTADO = {
  borrador: 'cotizada',
  aceptado: 'enviada al cliente',
  cliente_acepto: 'el cliente aceptó',
  cliente_rechazo: 'el cliente no aceptó',
  terminado: 'cerrado',
};
const ACCION = {
  borrador: 'Abrir la cotización',
  aceptado: 'Abrir la cotización',
  cliente_acepto: 'Contar cómo te fue',
  cliente_rechazo: 'Ver la cotización',
  terminado: 'Ver el cierre',
};

function detalle(v) {
  if (v.estado === 'terminado') {
    const dif = (v.ganancia_real ?? 0) - (v.ganancia_cotizada ?? 0);
    return `Ganancia cotizada ${plata(v.ganancia_cotizada)} · ${dif === 0 ? 'salió tal cual' : `${conSigno(dif)} en el viaje`}.`;
  }
  return `Ganancia cotizada. Para el cliente: ${plata(v.precio_cliente)}.`;
}

// «Tus viajes»: la única vista que entra como hoja. Cada viaje se expande al tocarlo.
export default function HojaViajes({ abierta, viajes, onCerrar, onAbrir }) {
  const [expandido, setExpandido] = useState(null);
  const cerrados = (viajes || []).filter((v) => v.estado === 'terminado');
  const ganado = cerrados.reduce((a, v) => a + (v.ganancia_real || 0), 0);
  const alternar = (id) => setExpandido((e) => (e === id ? null : id));

  return (
    <section className={`sheet${abierta ? ' on' : ''}`} id="sheet" aria-label="Tus viajes" inert={!abierta}>
      <button className="grab" id="grab" type="button" aria-label="Cerrar" onClick={onCerrar} />
      <h3>Tus viajes</h3>
      <p className="sum">
        {viajes == null ? 'Buscando tus viajes…'
          : cerrados.length ? (
            <>
              {ganado < 0 ? <>Vas <b style={{ color: 'var(--loss)' }}>{plata(-ganado)}</b> abajo</> : <>Llevas <b>{plata(ganado)}</b> ganados</>}
              {' '}en {cerrados.length} viaje{cerrados.length > 1 ? 's' : ''} cerrado{cerrados.length > 1 ? 's' : ''}.
            </>
          )
            : 'Todavía no cierras ningún viaje.'}
      </p>
      <div className="trips" id="tlist">
        {viajes && viajes.length === 0 && <p className="vacio">Aquí van a quedar tus cotizaciones. Dicta la primera con el micrófono.</p>}
        {(viajes || []).map((v) => {
          const cerrado = v.estado === 'terminado';
          const monto = cerrado ? conSigno(v.ganancia_real ?? 0) : plata(v.ganancia_cotizada ?? 0);
          const abierto = expandido === v.id;
          return (
            <div
              key={v.id} className="trip" role="button" tabIndex={0} aria-expanded={abierto}
              onClick={() => alternar(v.id)}
              onKeyDown={(e) => { if (e.target === e.currentTarget && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); alternar(v.id); } }}
            >
              <b>{[v.origen, v.destino].filter(Boolean).join(' → ') || 'Viaje sin ruta'}</b>
              <span className={`a${cerrado && (v.ganancia_real ?? 0) >= 0 ? ' pos' : ''}`}>{monto}</span>
              <small>{[fechaCorta(v.fecha), ESTADO[v.estado] || v.estado].filter(Boolean).join(' · ')}</small>
              <span className="x">
                <span>
                  {detalle(v)}
                  <br />
                  <button className="acc" type="button" tabIndex={abierto ? 0 : -1} onClick={(e) => { e.stopPropagation(); onAbrir(v); }}>
                    {ACCION[v.estado] || 'Abrir'}
                  </button>
                </span>
              </span>
            </div>
          );
        })}
      </div>
    </section>
  );
}
