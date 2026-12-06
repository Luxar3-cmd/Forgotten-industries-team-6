import { useEffect, useRef, useState } from 'react';

const SIN_MOVIMIENTO = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;

// Un monto que cuenta hasta su valor nuevo (expo-out, 0,95 s) en vez de saltar.
export default function Monto({ valor, formato, ms = 950, ...resto }) {
  const [visto, setVisto] = useState(SIN_MOVIMIENTO ? valor : 0);
  const desde = useRef(SIN_MOVIMIENTO ? valor : 0);

  useEffect(() => {
    if (SIN_MOVIMIENTO) { setVisto(valor); desde.current = valor; return undefined; }
    const origen = desde.current;
    const t0 = performance.now();
    let cuadro;
    const paso = (t) => {
      const p = Math.min(1, (t - t0) / ms);
      const actual = p < 1 ? origen + (valor - origen) * (1 - Math.pow(2, -10 * p)) : valor;
      desde.current = actual;
      setVisto(actual);
      if (p < 1) cuadro = requestAnimationFrame(paso);
    };
    cuadro = requestAnimationFrame(paso);
    return () => cancelAnimationFrame(cuadro);
  }, [valor, ms]);

  return <span {...resto}>{formato(visto)}</span>;
}
