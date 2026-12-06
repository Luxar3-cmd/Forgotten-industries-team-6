// La flota del camionero, de solo lectura, con lo que se añadió en el último turno.
// La gestión de la flota es por voz (sin formularios): esta tarjeta muestra el resultado.
import { plata } from '../lib/formato.js';

const TIPO = {
  por_km: 'por km', por_dia: 'por día', por_noche: 'por noche', por_viaje: 'por viaje',
  pct_subtotal: '% del subtotal', fijo_mes_prorrateado: 'fijo mensual', fijo_anual_prorrateado: 'fijo anual',
};

const nombreCamion = (c) => [c?.alias, c?.marca, c?.modelo].filter(Boolean).join(' · ') || 'tu camión';
const rinde = (c) => String(c?.rendimiento_cargado_km_l ?? '').replace('.', ',');
const monto = (m) => (m == null ? 'sin monto' : (m < 1 ? `${Math.round(m * 100)} %` : plata(m)));

function Regla({ r, onEliminar }) {
  return (
    <li className={r.activa_por_defecto ? '' : 'inactiva'}>
      <b>{r.nombre || r.clave}</b>
      <span>{TIPO[r.tipo_calculo] || r.tipo_calculo} · {monto(r.monto)}</span>
      <button className="x-regla" type="button" aria-label={`Eliminar ${r.nombre || r.clave}`} onClick={() => onEliminar(r)}>✕</button>
    </li>
  );
}

export default function TarjetaFlota({ flota, onEliminar }) {
  const { propuesto, ultimoCambio } = flota;
  const camiones = propuesto?.camiones || [];
  const globales = propuesto?.reglas || [];
  return (
    <section className="card on flota" id="flota" aria-label="Tu flota">
      <div className="in"><div className="lab">Tu flota</div></div>
      {camiones.map((c, i) => (
        <div key={c.id ?? 'nuevo'} className="flota-camion">
          <div className="flota-cab">
            <b>{nombreCamion(c)}</b>
            {c.es_principal && <span className="tag-principal">principal</span>}
          </div>
          <div className="flota-datos">
            {[c.marca, c.modelo].filter(Boolean).join(' ')}
            {c.ejes != null && <> · {c.ejes} ejes</>}
            {c.rendimiento_cargado_km_l != null && <> · rinde {rinde(c)} km/l</>}
            {c.peso_bruto_t != null && <> · {String(c.peso_bruto_t).replace('.', ',')} t</>}
          </div>
          {c.reglas.length > 0 ? (
            <ul className="flota-reglas">
              {c.reglas.map((r) => <Regla key={r.clave} r={r} onEliminar={(regla) => onEliminar(regla, i)} />)}
            </ul>
          ) : (
            <p className="flota-sin">Sin reglas todavía.</p>
          )}
        </div>
      ))}
      {globales.length > 0 && (
        <div className="flota-globales">
          <div className="lab">Globales del camionero</div>
          <ul className="flota-reglas">
            {globales.map((r) => <Regla key={r.clave} r={r} onEliminar={(regla) => onEliminar(regla, null)} />)}
          </ul>
        </div>
      )}
      {ultimoCambio && <div className="flota-cambio">{ultimoCambio}</div>}
    </section>
  );
}
