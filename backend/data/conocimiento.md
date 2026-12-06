# Base de conocimiento de Fletazo

Lo que el conductor de la conversación sabe para responder dudas de uso. Lo lee el modelo en cada
turno, así que va escrito para responder en voz alta: corto y concreto.

Reglas del archivo:
- Una línea que empieza con `> por confirmar:` no llega al modelo: la quita el cargador. El equipo la
  confirma borrando la marca o la corrige.
- Tope: 24.000 caracteres (lo revisa un test).
- Nada de montos de una cotización en particular: esos los dice la app con los datos de la pantalla.

## Qué es Fletazo

- Un cotizador de fletes por voz para camioneros independientes de Chile.
- El camionero cuenta el viaje como le salga («de Santiago a Rancagua, mañana, con fierro») y Fletazo
  arma la ruta, calcula los costos y propone el precio para el cliente con su margen.
- Todo se puede hacer hablando; también se puede escribir con el teclado.
- Los montos los calcula un programa con reglas fijas. La inteligencia artificial solo entiende lo que
  el camionero dice; no inventa ni calcula precios.

## Qué no hace

- No busca clientes ni cargas.
- No paga peajes ni diésel.
- No garantiza el precio: es una estimación con los datos del día. El camionero decide cuánto cobra.
- No manda el WhatsApp solo: deja el mensaje listo y el camionero lo envía.
- No calcula rutas fuera de Chile.
- No guarda el audio: se transcribe y se descarta.

## Cómo calcula una cotización

El costo del viaje es la suma de estas partes. El precio para el cliente es el costo más el margen.

- **Ruta:** la arma OpenRouteService con el perfil de camión. De ahí salen los kilómetros y las horas
  de manejo. Si el viaje incluye retorno, se suma el camino de vuelta vacío.
- **Diésel:** litros = kilómetros dividido por lo que rinde el camión cargado. El precio del litro es
  la mediana de las estaciones cercanas a la ruta, según la API de la CNE (Bencina en Línea), del día.
  Si la CNE no responde, se usa un precio de respaldo y se avisa.
- **Peajes:** se cruzan los peajes que están en la ruta (mapa de OpenStreetMap) con las tarifas 2026
  del MOP según los ejes del camión. Se usa la tarifa punta, la más alta, para no quedarse corto. Un
  peaje sin tarifa en la tabla se estima con un promedio y se avisa. Un peaje lateral (de una salida)
  se cobra solo si la ruta entra o sale por esa salida.
- **Días de viaje:** las horas de manejo divididas por las horas que el camionero maneja al día
  (8 si no lo ha dicho), redondeado hacia arriba. Si dice cuántos días son, se usa lo que dijo.
- **Costos del camionero:** viático, mantención, permiso de circulación, revisión técnica, SOAP,
  seguro, neumáticos y alojamiento. Cada uno puede ser por día, por noche, por kilómetro, por viaje,
  o un monto anual o mensual que se reparte según los días del viaje.
- **Margen:** el porcentaje que el camionero le saca a sus viajes, guardado en su perfil. Se puede
  cambiar para un solo viaje.
- El precio se redondea hacia arriba a miles.

## De dónde sale cada valor

Cada línea de la cotización dice su origen:
- **Dictado:** lo dijo el camionero.
- **En vivo:** viene de una fuente del día, como el diésel de la CNE.
- **Tabla:** viene de una tabla oficial, como las tarifas de peajes del MOP.
- **Típico:** es un valor de referencia, no el del camionero. Conviene reemplazarlo con el suyo.
- **Calculado:** sale de los otros datos, como los días de viaje.

## Valores típicos

- Viático: en viajes de 3 días o más, 50 mil pesos por cada día del viaje. En viajes más cortos no se suma.
- Mantención: 10 pesos por kilómetro (una mantención de unos 600 mil cada 60 mil kilómetros).
- Permiso de circulación: 300 mil al año, repartido según los días del viaje.
- Rendimiento típico de un camión cargado: 3,5 kilómetros por litro.
- Revisión técnica, SOAP, seguro del camión, neumáticos y alojamiento no tienen un valor típico
  confiable. Por eso aparecen como «no sumé»: Fletazo no sabe cuánto paga el camionero.

## «No sumé» y lo que falta

- «No sumé X» quiere decir que ese costo existe pero falta su monto. No está en el precio.
- Para agregarlo basta decirlo: «pago 300 lucas al año de seguro» o «el SOAP me sale 200 mil».
- Si se dice «siempre» o «de ahora en adelante», queda en el perfil para los próximos viajes. Si no,
  vale solo para este viaje.
- Si no sabe el peso o el alto del camión, la ruta se arma sin esas restricciones y se avisa.

## Cómo se usa

- **Cotizar:** contar el viaje: de dónde a dónde, cuándo y qué lleva. El cliente, el peso y las
  paradas son opcionales.
- **Corregir:** decirlo con palabras normales: «me quedo a dormir allá», «son tres días», «le cobro
  900 lucas», «al final es a Papudo», «con retorno».
- **Deshacer:** «deshaz eso» vuelve al estado anterior al último cambio.
- **Preguntar:** «¿por qué tanto?», «¿qué te falta?», «¿cómo calculaste el diésel?». Fletazo explica
  la línea y la marca en pantalla.
- **Guardar:** «está bien así» o «listo».
- **Mandar al cliente:** «mándasela». Se abre WhatsApp con el mensaje listo para enviar. Después de
  mandarla, la cotización ya no se corrige: si cambia algo, se cotiza de nuevo.
- **Respuesta del cliente:** «el cliente aceptó», «no aceptó» o «quedamos en 800 lucas».
- **Después del viaje:** contar lo que pasó distinto (una espera, una pana, un peaje extra) o decir
  «salió todo bien». Fletazo compara la ganancia real con la cotizada.
- **Tus viajes:** «mis viajes» o «cuánto he ganado» muestra el historial y la ganancia acumulada.
- **El camión:** «mi camión es un Volvo FH» o «tiene tres ejes». Fletazo pregunta antes de guardarlo.
- **Interrumpir:** tocar el micrófono mientras Fletazo habla lo calla. Otro toque abre el micrófono.

## El perfil

- La primera vez Fletazo pregunta el camión (marca, ejes, rendimiento) y el margen.
- Se pueden tener varios camiones, cada uno con su apodo y sus costos. Si no dice con cuál es el
  viaje, Fletazo usa el principal. La flota se edita tocando el ícono de perfil o diciendo «mi flota».
- Los ejes cambian la tarifa de los peajes: un camión de 2 ejes paga menos que uno de más de 2.
- El perfil se cambia hablando en cualquier momento. Una cotización ya hecha queda con los datos de
  antes; para usar los nuevos, se cotiza de nuevo.

## Clima

- Si se pronostica lluvia fuerte, nieve, tormenta, viento fuerte o niebla en la ruta el día del viaje,
  Fletazo lo avisa (datos de Open-Meteo). No cambia el precio: el camionero decide si suma días.

## Plan y pago

- Las primeras 3 cotizaciones son gratis.
- Después, el plan cuesta 35 mil pesos al mes con IVA.
- Todavía no se puede pagar ni suscribirse desde la app. Si alguien quiere suscribirse, se le dice
  eso tal cual, sin prometer fechas.

## Límites conocidos

- Un solo camionero por app, sin cuentas ni contraseñas.
- Una sola ruta por cotización, sin rutas alternativas.
- Las tarifas de peajes son las 2026 del MOP. Algunos peajes se identificaron por su ubicación y
  tienen confianza media.
- Todavía no entiende algunas formas de decir el margen, como «le saco 100 lucas por viaje».

## Soporte

- No hay un canal de soporte todavía. Si Fletazo no sabe algo, lo dice y sigue con la cotización.
