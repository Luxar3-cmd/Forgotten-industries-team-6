// El apartado Perfil: la flota de camiones y toda la lógica de costos de cada uno.
// Se abre como hoja desde la barra superior; la gestión de costos vive aquí, no en la cotización.
import { useEffect, useState } from 'react';
import { plata, pct } from '../lib/formato.js';

const TIPOS = [
  ['por_km', 'por km'], ['por_dia', 'por día'], ['por_noche', 'por noche'], ['por_viaje', 'por viaje'],
  ['pct_subtotal', '% del subtotal'], ['fijo_mes_prorrateado', 'fijo mensual prorrateado'], ['fijo_anual_prorrateado', 'fijo anual prorrateado'],
];

const nombreCamion = (c) => [c?.alias, c?.marca, c?.modelo].filter(Boolean).join(' · ') || 'tu camión';

function Campo({ etiqueta, valor, onChange, tipo = 'text', paso, placeholder }) {
  return (
    <label className="campo">
      <span>{etiqueta}</span>
      <input
        type={tipo} step={paso} inputMode={tipo === 'number' ? 'decimal' : undefined}
        value={valor ?? ''} placeholder={placeholder}
        onChange={(e) => onChange(tipo === 'number' ? (e.target.value === '' ? null : Number(e.target.value)) : e.target.value)}
      />
    </label>
  );
}

function ReglaRow({ regla, onChange, onDelete }) {
  return (
    <div className="regla-row">
      <div className="regla-info">
        <b>{regla.nombre || regla.clave}</b>
        <select value={regla.tipo_calculo} onChange={(e) => onChange({ ...regla, tipo_calculo: e.target.value })} aria-label="Tipo de cálculo">
          {TIPOS.map(([valor, texto]) => <option key={valor} value={valor}>{texto}</option>)}
        </select>
      </div>
      <input
        type="number" inputMode="decimal" step="any"
        value={regla.monto ?? ''} placeholder="monto" aria-label="Monto"
        onChange={(e) => onChange({ ...regla, monto: e.target.value === '' ? null : Number(e.target.value) })}
      />
      <label className="activa">
        <input type="checkbox" checked={!!regla.activa_por_defecto} onChange={(e) => onChange({ ...regla, activa_por_defecto: e.target.checked })} />
        activa
      </label>
      <button className="borra" type="button" aria-label={`Borrar ${regla.nombre || regla.clave}`} onClick={() => onDelete(regla.clave)}>✕</button>
    </div>
  );
}

function Reglas({ reglas, onChange, onDelete, onAgregar, etiqueta }) {
  const [nombre, setNombre] = useState('');
  const [tipo, setTipo] = useState('por_dia');
  return (
    <div className="reglas">
      <div className="reglas-h">{etiqueta}</div>
      {reglas.map((r) => (
        <ReglaRow
          key={r.clave}
          regla={r}
          onChange={(nueva) => onChange(r.clave, nueva)}
          onDelete={(clave) => onDelete(clave)}
        />
      ))}
      {reglas.length === 0 && <p className="vacio">Sin reglas todavía.</p>}
      <form className="regla-nueva" onSubmit={(e) => {
        e.preventDefault();
        if (!nombre.trim()) return;
        onAgregar({ clave: nombre.trim().toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9]+/g, '_').replace(/^_|_$/g, '') || 'regla',
          nombre: nombre.trim(), tipo_calculo: tipo, monto: null, min_dias: null, activa_por_defecto: true, origen: 'dictado', fuente: null });
        setNombre('');
      }}>
        <input value={nombre} onChange={(e) => setNombre(e.target.value)} placeholder="Nueva regla…" aria-label="Nueva regla" />
        <select value={tipo} onChange={(e) => setTipo(e.target.value)} aria-label="Tipo de la nueva regla">
          {TIPOS.map(([valor, texto]) => <option key={valor} value={valor}>{texto}</option>)}
        </select>
        <button type="submit" className="mini">Agregar</button>
      </form>
    </div>
  );
}

export default function HojaPerfil({ abierta, perfil, ocupado, error, onCerrar, onGuardar }) {
  const [local, setLocal] = useState(null);
  useEffect(() => {
    if (abierta) setLocal(perfil ? JSON.parse(JSON.stringify(perfil)) : null);
  }, [abierta, perfil]);

  if (!abierta) return null;

  const guardar = () => onGuardar(local);

  const cambiarCamion = (id, parche) => setLocal((l) => ({
    ...l,
    camiones: l.camiones.map((c) => (c.id === id ? { ...c, ...parche } : c)),
  }));

  const agregarCamion = () => setLocal((l) => ({
    ...l,
    camiones: [...l.camiones, {
      id: null, alias: null, marca: '', modelo: '', anio: null, ejes: null,
      rendimiento_cargado_km_l: null, rendimiento_vacio_km_l: null, peso_bruto_t: null, altura_m: null,
      es_principal: false, origenes: {}, reglas: [],
    }],
  }));

  const borrarCamion = (id) => setLocal((l) => ({
    ...l,
    camiones: l.camiones.filter((c) => c.id !== id),
  }));

  const marcarPrincipal = (id) => setLocal((l) => ({
    ...l,
    camiones: l.camiones.map((c) => ({ ...c, es_principal: c.id === id })),
  }));

  const cambiarReglaCamion = (id, clave, nueva) => setLocal((l) => ({
    ...l,
    camiones: l.camiones.map((c) => (c.id === id ? { ...c, reglas: c.reglas.map((r) => (r.clave === clave ? nueva : r)) } : c)),
  }));

  const borrarReglaCamion = (id, clave) => setLocal((l) => ({
    ...l,
    camiones: l.camiones.map((c) => (c.id === id ? { ...c, reglas: c.reglas.filter((r) => r.clave !== clave) } : c)),
  }));

  const agregarReglaCamion = (id, nueva) => setLocal((l) => ({
    ...l,
    camiones: l.camiones.map((c) => (c.id === id ? { ...c, reglas: [...c.reglas, nueva] } : c)),
  }));

  const cambiarReglaGlobal = (clave, nueva) => setLocal((l) => ({
    ...l,
    reglas: l.reglas.map((r) => (r.clave === clave ? nueva : r)),
  }));

  const borrarReglaGlobal = (clave) => setLocal((l) => ({
    ...l,
    reglas: l.reglas.filter((r) => r.clave !== clave),
  }));

  const agregarReglaGlobal = (nueva) => setLocal((l) => ({
    ...l,
    reglas: [...l.reglas, nueva],
  }));

  if (!local) return null;

  return (
    <section className={`sheet on`} id="sheet-perfil" aria-label="Perfil">
      <button className="grab" id="grab-perfil" type="button" aria-label="Cerrar" onClick={onCerrar} />
      <h3>Perfil</h3>
      <p className="sum">{local.camiones.length} camión{local.camiones.length !== 1 ? 'es' : ''} en tu flota. La gestión de costos vive aquí.</p>

      <div className="perfil-cuerpo" id="perfil-cuerpo">
        <div className="flota" id="flota">
        {local.camiones.map((c) => (
          <div key={c.id ?? 'nuevo'} className={`camion-card${c.es_principal ? ' principal' : ''}`}>
            <div className="camion-cab">
              <div className="camion-nom">
                <b>{nombreCamion(c)}</b>
                {c.es_principal && <span className="tag-principal">principal</span>}
              </div>
              <div className="camion-acc">
                {!c.es_principal && <button className="mini" type="button" onClick={() => marcarPrincipal(c.id)}>Marcar principal</button>}
                <button className="borra" type="button" aria-label={`Borrar ${nombreCamion(c)}`} onClick={() => borrarCamion(c.id)}>✕</button>
              </div>
            </div>
            <div className="camion-grid">
              <Campo etiqueta="Alias" valor={c.alias} onChange={(v) => cambiarCamion(c.id, { alias: v || null })} placeholder="el 3/4" />
              <Campo etiqueta="Marca" valor={c.marca} onChange={(v) => cambiarCamion(c.id, { marca: v })} />
              <Campo etiqueta="Modelo" valor={c.modelo} onChange={(v) => cambiarCamion(c.id, { modelo: v })} />
              <Campo etiqueta="Ejes" tipo="number" valor={c.ejes} onChange={(v) => cambiarCamion(c.id, { ejes: v })} placeholder="2" />
              <Campo etiqueta="Rend. cargado" tipo="number" paso="0.1" valor={c.rendimiento_cargado_km_l} onChange={(v) => cambiarCamion(c.id, { rendimiento_cargado_km_l: v })} placeholder="8" />
              <Campo etiqueta="Rend. vacío" tipo="number" paso="0.1" valor={c.rendimiento_vacio_km_l} onChange={(v) => cambiarCamion(c.id, { rendimiento_vacio_km_l: v })} placeholder="8" />
              <Campo etiqueta="Peso bruto (t)" tipo="number" paso="0.5" valor={c.peso_bruto_t} onChange={(v) => cambiarCamion(c.id, { peso_bruto_t: v })} />
              <Campo etiqueta="Altura (m)" tipo="number" paso="0.1" valor={c.altura_m} onChange={(v) => cambiarCamion(c.id, { altura_m: v })} />
            </div>
            <Reglas
              reglas={c.reglas}
              etiqueta="Reglas de este camión"
              onChange={(clave, nueva) => cambiarReglaCamion(c.id, clave, nueva)}
              onDelete={(clave) => borrarReglaCamion(c.id, clave)}
              onAgregar={(nueva) => agregarReglaCamion(c.id, nueva)}
            />
          </div>
        ))}
          <button className="mini grande" type="button" onClick={agregarCamion}>+ Agregar camión</button>
        </div>

        <Reglas
          reglas={local.reglas}
          etiqueta="Globales del camionero"
          onChange={cambiarReglaGlobal}
          onDelete={borrarReglaGlobal}
          onAgregar={agregarReglaGlobal}
        />
      </div>

      {error && <p className="error">{error}</p>}
      <div className="pie">
        <button className="guardar" type="button" disabled={ocupado} onClick={guardar}>Guardar</button>
        <button className="mini" type="button" onClick={onCerrar}>Cerrar</button>
      </div>
    </section>
  );
}
