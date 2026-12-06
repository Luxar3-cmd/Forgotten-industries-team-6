import Monto from './Monto.jsx';
import { Fila, useEntrada } from './TarjetaCotizacion.jsx';
import { plata, conSigno } from '../lib/formato.js';

// Después del viaje: lo que salió distinto y la ganancia real frente a la cotizada.
export default function TarjetaPostViaje({ post }) {
  const on = useEntrada();
  const r = post.res;
  const dif = r ? r.ganancia_real - r.ganancia_cotizada : 0;
  return (
    <section className={`card${on ? ' on' : ''}${post.cerrado ? ' settled' : ''}`} id="post" aria-label="Después del viaje">
      <Fila p="saved" on={!!post.cerrado}>
        <div className="in saved">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round"><path pathLength="1" d="M5 12l5 5L20 7" /></svg>
          Viaje cerrado
        </div>
      </Fila>
      <Fila p="head" on>
        <div className="in">
          <div className="route" style={{ fontSize: 19 }}>{post.ruta}</div>
          <div className="meta">{[post.fecha, post.precio != null ? `cotizado en ${plata(post.precio)}` : null].filter(Boolean).join(' · ')}</div>
        </div>
      </Fila>
      {(r?.imprevistos || []).map((i, n) => (
        <Fila key={i.id ?? n} p="imp" on>
          <div className="in kv"><span>{i.descripcion || i.tipo}</span><b>{conSigno(-Math.abs(i.monto_clp))}</b></div>
        </Fila>
      ))}
      <Fila p="real" on={!!r}>
        <div className="in" style={{ borderTop: '1px solid var(--line)' }}>
          <div className="lab">{r && r.ganancia_real < 0 ? 'Perdiste en este viaje' : 'Ganaste de verdad'}</div>
          {r && <Monto className="real" id="real" style={{ display: 'block', color: r.ganancia_real < 0 ? 'var(--loss)' : undefined }} valor={r.ganancia_real} formato={plata} />}
          {r && (
            <div className="gan" id="diff">
              {dif === 0
                ? <>Igual a la ganancia cotizada de {plata(r.ganancia_cotizada)}</>
                : <><b style={dif > 0 ? { color: 'var(--gain)' } : undefined}>{conSigno(dif)}</b> frente a la ganancia cotizada de {plata(r.ganancia_cotizada)}</>}
            </div>
          )}
        </div>
      </Fila>
    </section>
  );
}
