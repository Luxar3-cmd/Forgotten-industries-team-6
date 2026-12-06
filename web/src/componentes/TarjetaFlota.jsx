// La flota del camionero: campos editables a mano, reglas con X y un «+» para agregar camión.
// La gestión es por voz y por teclado desde la misma tarjeta.
import { plata } from '../lib/formato.js';

const TIPO = {
  por_km: 'por km', por_dia: 'por día', por_noche: 'por noche', por_viaje: 'por viaje',
  pct_subtotal: '% del subtotal', fijo_mes_prorrateado: 'fijo mensual', fijo_anual_prorrateado: 'fijo anual',
};

const nombreCamion = (c) => [c?.alias, c?.marca, c?.modelo].filter(Boolean).join(' · ') || 'tu camión';
const rinde = (c) => String(c?.rendimiento_cargado_km_l ?? '').replace('.', ',');
const monto = (m) => (m == null ? 'sin monto' : (m < 1 ? `${Math.round(m * 100)} %` : plata(m)));

const TIPOS_CLAVE = ['por_km', 'por_dia', 'por_noche', 'por_viaje', 'pct_subtotal', 'fijo_mes_prorrateado', 'fijo_anual_prorrateado'];

function Regla({ r, onEliminar, onCambiar, onGuardar }) {
  return (
    <li className={r.activa_por_defecto ? '' : 'inactiva'}>
      <div className="regla-linea">
        <input className="regla-nombre" value={r.nombre || r.clave} aria-label="Nombre de la regla"
          onChange={(e) => onCambiar('nombre', e.target.value)} onBlur={onGuardar} />
        <button className="x-regla" type="button" aria-label={`Eliminar ${r.nombre || r.clave}`} onClick={() => onEliminar(r)}>✕</button>
      </div>
      <div className="regla-linea">
        <select className="regla-tipo" value={r.tipo_calculo} aria-label="Tipo de cálculo"
          onChange={(e) => onCambiar('tipo_calculo', e.target.value)}>
          {TIPOS_CLAVE.map((t) => <option key={t} value={t}>{TIPO[t] || t}</option>)}
        </select>
        <input className="regla-monto" type="number" inputMode="decimal" step="any"
          value={r.monto ?? ''} placeholder="monto" aria-label="Monto"
          onChange={(e) => onCambiar('monto', e.target.value === '' ? null : Number(e.target.value))} onBlur={onGuardar} />
        <label className="activa" title="Activa">
          <input type="checkbox" checked={!!r.activa_por_defecto}
            onChange={(e) => onCambiar('activa_por_defecto', e.target.checked)} />
          activa
        </label>
      </div>
    </li>
  );
}

function Campo({ etiqueta, valor, onChange, onBlur, tipo = 'text', paso, placeholder, unidad }) {
  return (
    <label className="campo">
      <span>{etiqueta}</span>
      <div className="campo-val">
        <input
          type={tipo} step={paso} inputMode={tipo === 'number' ? 'decimal' : undefined}
          value={valor ?? ''} placeholder={placeholder}
          onChange={(e) => onChange(tipo === 'number' ? (e.target.value === '' ? null : Number(e.target.value)) : e.target.value)}
          onBlur={onBlur}
        />
        {unidad && <span className="unidad">{unidad}</span>}
      </div>
    </label>
  );
}

export default function TarjetaFlota({ flota, onEliminar, onCambiar, onAgregar, onGuardar, onCambiarRegla }) {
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
          <div className="flota-campos">
            <Campo etiqueta="Alias" valor={c.alias} placeholder="el 3/4" onChange={(v) => onCambiar(i, 'alias', v || null)} onBlur={onGuardar} />
            <Campo etiqueta="Marca" valor={c.marca} placeholder="Mercedes-Benz" onChange={(v) => onCambiar(i, 'marca', v)} onBlur={onGuardar} />
            <Campo etiqueta="Modelo" valor={c.modelo} placeholder="Actros" onChange={(v) => onCambiar(i, 'modelo', v)} onBlur={onGuardar} />
            <Campo etiqueta="Ejes" tipo="number" valor={c.ejes} placeholder="2" unidad="ejes" onChange={(v) => onCambiar(i, 'ejes', v)} onBlur={onGuardar} />
            <Campo etiqueta="Rend. cargado" tipo="number" paso="0.1" valor={c.rendimiento_cargado_km_l} placeholder="8" unidad="km/l" onChange={(v) => onCambiar(i, 'rendimiento_cargado_km_l', v)} onBlur={onGuardar} />
            <Campo etiqueta="Rend. vacío" tipo="number" paso="0.1" valor={c.rendimiento_vacio_km_l} placeholder="8" unidad="km/l" onChange={(v) => onCambiar(i, 'rendimiento_vacio_km_l', v)} onBlur={onGuardar} />
            <Campo etiqueta="Peso bruto" tipo="number" paso="0.5" valor={c.peso_bruto_t} placeholder="18" unidad="t" onChange={(v) => onCambiar(i, 'peso_bruto_t', v)} onBlur={onGuardar} />
            <Campo etiqueta="Altura" tipo="number" paso="0.1" valor={c.altura_m} placeholder="4" unidad="m" onChange={(v) => onCambiar(i, 'altura_m', v)} onBlur={onGuardar} />
          </div>
          {c.reglas.length > 0 ? (
            <ul className="flota-reglas">
              {c.reglas.map((r) => <Regla key={r.clave} r={r} onEliminar={(regla) => onEliminar(regla, i)} onCambiar={(campo, valor) => onCambiarRegla(i, r.clave, campo, valor)} onGuardar={onGuardar} />)}
            </ul>
          ) : (
            <p className="flota-sin">Sin reglas todavía.</p>
          )}
        </div>
      ))}
      <button className="flota-add" type="button" onClick={onAgregar}>+ Agregar camión</button>
      {globales.length > 0 && (
        <div className="flota-globales">
          <div className="lab">Globales del camionero</div>
          <ul className="flota-reglas">
            {globales.map((r) => <Regla key={r.clave} r={r} onEliminar={(regla) => onEliminar(regla, null)} onCambiar={(campo, valor) => onCambiarRegla(null, r.clave, campo, valor)} onGuardar={onGuardar} />)}
          </ul>
        </div>
      )}
      {ultimoCambio && <div className="flota-cambio">{ultimoCambio}</div>}
    </section>
  );
}
