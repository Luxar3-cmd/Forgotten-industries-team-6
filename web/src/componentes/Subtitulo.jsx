import { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'motion/react';

const RESORTE = [0.2, 0.9, 0.25, 1];
// Mientras la app piensa, la frase anterior sale y entra esta, que cambia si tarda: así no parece pegada.
const PENSANDO = [[0, 'Pensando'], [4000, 'Sigo en eso'], [12000, 'Está tardando más de lo normal']];

// Una sola línea con la frase actual de la IA. La nueva entra desde abajo y la anterior sale hacia arriba.
export default function Subtitulo({ texto, pensando }) {
  const [paso, setPaso] = useState(0);
  useEffect(() => {
    setPaso(0);
    if (!pensando) return undefined;
    const relojes = PENSANDO.slice(1).map(([ms], i) => setTimeout(() => setPaso(i + 1), ms));
    return () => relojes.forEach(clearTimeout);
  }, [pensando]);

  const frase = pensando ? PENSANDO[paso][1] : texto;
  return (
    <div className="say" aria-live="polite">
      <AnimatePresence initial={false}>
        {frase ? (
          <motion.p
            key={pensando ? `pensando-${paso}` : frase}
            className={pensando ? 'line pensando' : 'line'}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            transition={{ opacity: { duration: 0.35 }, y: { duration: 0.5, ease: RESORTE } }}
          >
            {frase}
            {pensando && <span className="puntos" aria-hidden="true"><i /><i /><i /></span>}
          </motion.p>
        ) : null}
      </AnimatePresence>
    </div>
  );
}
