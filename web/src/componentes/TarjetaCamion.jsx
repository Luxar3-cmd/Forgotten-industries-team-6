// «¿Es este?»: lo que la IA entendió del camión, con una foto de referencia si la encontró.
// Nada se guarda hasta que el camionero confirma, por voz o tocando.

export const nombreCamion = (c) => [c?.alias, c?.marca, c?.modelo].filter(Boolean).join(' · ') || 'tu camión';
export const rinde = (c) => String(c?.rendimiento_cargado_km_l ?? '').replace('.', ',');

export default function TarjetaCamion({ camion, ocupado, onSi, onNo }) {
  const { c, foto, motivo, buscando } = camion;
  const numeros = motivo === 'numeros'; // cambian los ejes o el rendimiento del mismo camión: sin foto
  return (
    <section className="card on camion" id="camion" aria-label="Confirmar el camión">
      <div className="in">
        <div className="lab">{numeros ? '¿Anoto estos datos de tu camión?' : '¿Es este tu camión?'}</div>
        {numeros ? null : foto ? (
          <figure className="cam-foto">
            <img src={foto.url} alt={`Foto de referencia de un ${nombreCamion(c)}`} />
            <figcaption>
              Foto de referencia · <a href={foto.pagina} target="_blank" rel="noopener noreferrer">{[foto.autor, foto.licencia].filter(Boolean).join(', ') || 'Wikimedia Commons'}</a>
            </figcaption>
          </figure>
        ) : (
          <p className="cam-sin">
            {buscando ? 'Buscando una foto…' : motivo === 'sin_red' ? 'No pude buscar la foto.' : 'No encontré una foto de ese modelo.'}
          </p>
        )}
      </div>
      <div className="in kv"><span>Camión</span><b>{nombreCamion(c)}</b></div>
      {c?.alias && <div className="in kv"><span>Alias</span><b>{c.alias}</b></div>}
      {c?.ejes != null && <div className="in kv"><span>Ejes</span><b>{c.ejes}</b></div>}
      {c?.rendimiento_cargado_km_l != null && <div className="in kv"><span>Rinde cargado</span><b>{rinde(c)} km/l</b></div>}
      <div className="in">
        <div className="seg dos" role="group" aria-label="¿Es este tu camión?">
          <button className="pill" type="button" disabled={ocupado} onClick={onSi}>{numeros ? 'Sí, anótalo' : 'Sí, es ese'}</button>
          <button className="pill" type="button" disabled={ocupado} onClick={onNo}>{numeros ? 'No' : 'No, es otro'}</button>
        </div>
      </div>
    </section>
  );
}
