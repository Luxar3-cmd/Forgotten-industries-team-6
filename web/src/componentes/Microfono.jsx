import { forwardRef } from 'react';

const ETIQUETA = {
  rest: 'Hablar',
  listen: 'Te estoy escuchando. Toca para enviar',
  open: 'Conversación abierta',
  think: 'Calculando',
  ai: 'La IA está hablando. Toca para interrumpir',
  off: 'Micrófono apagado. Toca para hablar',
};

// El micrófono fijo de abajo. Cambia de forma con `estado`; el halo sigue la voz con la variable --amp.
const Microfono = forwardRef(function Microfono({ estado, invitar, onClick }, ref) {
  return (
    <button ref={ref} className={`mic${invitar ? ' cue' : ''}`} data-s={estado} type="button" aria-label={ETIQUETA[estado] || 'Hablar'} onClick={onClick}>
      <span className="halo" /><span className="ring" /><span className="ring r2" /><span className="core" />
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
        <rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
      </svg>
      <span className="wave"><i /><i /><i /><i /></span>
    </button>
  );
});

export default Microfono;
