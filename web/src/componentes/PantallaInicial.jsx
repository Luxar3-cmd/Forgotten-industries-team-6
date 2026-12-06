import { useState } from 'react';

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
        <svg className="lg" viewBox="0 0 440 150" aria-hidden="true">
          <rect x="4" y="4" width="432" height="142" rx="18" fill="#FFFFFF" stroke="#111111" strokeWidth="3" />
          <rect x="14" y="14" width="412" height="122" rx="12" fill="none" stroke="#111111" strokeWidth="3" />
          <circle cx="29" cy="75" r="5" fill="#CCCCCC" stroke="#888888" />
          <circle cx="411" cy="75" r="5" fill="#CCCCCC" stroke="#888888" />
          <g transform="translate(44 102)">
            <path fill="#111111" d="M5.9 0.0V-53.2H42.4V-42.8H16.9V-32.6H33.1V-22.3H16.9V0.0Z" />
            <path fill="#111111" d="M51.9 0.0V-53.2H62.9V-10.6H88.4V0.0Z" />
            <path fill="#111111" d="M97.1 0.0V-53.2H134.5V-42.8H108.1V-32.6H123.2V-22.3H108.1V-10.4H136.1V0.0Z" />
            <path fill="#111111" d="M158.9 0.0V-42.7H143.7V-53.2H185.1V-42.7H169.9V0.0Z" />
            <path fill="#F28C28" d="M191.3 0.0 212.0 -53.2H222.4L243.2 0.0H231.3L227.3 -10.7H207.2L203.2 0.0ZM210.8 -20.7H223.6L218.7 -33.2Q218.5 -33.7 218.2 -34.5Q217.9 -35.2 217.6 -36.0Q217.4 -36.7 217.2 -37.4Q217.0 -36.7 216.7 -36.0Q216.5 -35.2 216.2 -34.5Q215.9 -33.7 215.6 -33.2Z" />
            <path fill="#F28C28" d="M250.2 0.0V-8.1L276.9 -42.9H251.9V-53.2H291.4V-45.1L264.4 -10.3H291.4V0.0Z" />
            <path fill="#F28C28" d="M324.6 0.9Q318.2 0.9 313.8 -1.5Q309.3 -3.9 306.5 -7.9Q303.8 -11.9 302.5 -16.8Q301.2 -21.7 301.2 -26.6Q301.2 -31.5 302.5 -36.4Q303.8 -41.3 306.5 -45.3Q309.3 -49.3 313.8 -51.7Q318.2 -54.1 324.6 -54.1Q331.1 -54.1 335.5 -51.7Q340.0 -49.3 342.7 -45.3Q345.5 -41.3 346.7 -36.4Q348.0 -31.5 348.0 -26.6Q348.0 -21.7 346.7 -16.8Q345.5 -11.9 342.7 -7.9Q340.0 -3.9 335.5 -1.5Q331.1 0.9 324.6 0.9ZM324.6 -9.7Q328.0 -9.7 330.3 -11.2Q332.6 -12.8 334.0 -15.3Q335.4 -17.9 336.0 -20.9Q336.7 -23.8 336.7 -26.6Q336.7 -29.6 336.1 -32.6Q335.5 -35.6 334.1 -38.1Q332.7 -40.6 330.4 -42.1Q328.0 -43.6 324.6 -43.6Q321.2 -43.6 318.9 -42.0Q316.6 -40.5 315.2 -37.9Q313.8 -35.4 313.2 -32.4Q312.5 -29.4 312.5 -26.6Q312.5 -23.7 313.2 -20.7Q313.8 -17.7 315.2 -15.2Q316.6 -12.7 319.0 -11.2Q321.3 -9.7 324.6 -9.7Z" />
          </g>
        </svg>
        <span className="hint">Presiona aquí para avanzar</span>
      </button>
    </div>
  );
}
