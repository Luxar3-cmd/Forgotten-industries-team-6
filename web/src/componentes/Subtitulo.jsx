import { AnimatePresence, motion } from 'motion/react';

const RESORTE = [0.2, 0.9, 0.25, 1];

// Una sola línea con la frase actual de la IA. La nueva entra desde abajo y la anterior sale hacia arriba.
export default function Subtitulo({ texto }) {
  return (
    <div className="say" aria-live="polite">
      <AnimatePresence initial={false}>
        {texto ? (
          <motion.p
            key={texto}
            className="line"
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -10 }}
            transition={{ opacity: { duration: 0.35 }, y: { duration: 0.5, ease: RESORTE } }}
          >
            {texto}
          </motion.p>
        ) : null}
      </AnimatePresence>
    </div>
  );
}
