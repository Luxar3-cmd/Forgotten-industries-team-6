import { useState } from 'react';
import Patente from './Patente.jsx';

// Pantalla inicial de docs/identidad/maqueta-pantalla-inicial.html (Pía): la patente FLETAZO con AZO
// en naranja. Al tocarla se desvanece y queda la pantalla principal. Sale cada vez que se abre la app.
export default function PantallaInicial() {
  const [fase, setFase] = useState('visible');

  if (fase === 'fuera') return null;

  return (
    <div className={`inicial${fase === 'saliendo' ? ' gone' : ''}`} onTransitionEnd={(e) => {
      if (e.target === e.currentTarget && fase === 'saliendo') setFase('fuera');
    }}>
      <button className="tap" type="button" aria-label="Presiona aquí para avanzar" onClick={() => setFase('saliendo')}>
        <Patente className="lg" />
        <span className="hint">Presiona aquí para avanzar</span>
      </button>
    </div>
  );
}
