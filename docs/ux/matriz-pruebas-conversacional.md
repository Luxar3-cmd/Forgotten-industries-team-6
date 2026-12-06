# Matriz de pruebas del flujo conversacional

Estresa cada punto de control del cotizador por voz con casos típicos y casos borde. El comportamiento esperado sale de `brainstorming/cotizador/ux-conversacional/decisiones-ux.md` (fuera del repo), de `PRODUCT.md` y del backend en `integracion`.

**Cómo leerla**
- **Tipo:** **T** es un caso típico. **B** es un caso borde. **E** es estrés: infraestructura, ruido o abuso.
- **Prioridad:**
  - **P0:** la plata queda mal o la demo se cae.
  - **P1:** el camionero se traba o pierde lo que dijo.
  - **P2:** es molesto, pero hay salida.
- **Esperado:** lo que debe pasar en tres capas: la voz de la IA, la tarjeta y el backend. Aplica las reglas transversales (sección 0).
- **Hoy:** el resultado real cuando se verificó.
  - **«Verificado: …»** salió de probar la extracción contra Mistral con el prompt del backend (6 dic 2026, una corrida por frase, temperatura 0).
  - **«Código: …»** sale de leer el backend, sin ejecutarlo.
  - Vacío significa que no está verificado.
- Para correr un caso: dictarlo (o escribirlo) en el estado previo indicado y comparar con «Esperado». Anotar en «Hoy» el resultado y la fecha.

## 0. Reglas transversales (aplican a todas las filas)

| Regla | Origen |
|---|---|
| Nunca una pantalla de error: todo se recupera conversando, en una línea | decisiones-ux |
| Tras 2 fallas seguidas en el mismo dato, la IA ofrece escribir | decisiones-ux |
| La plata la calcula el código. Ningún monto que el camionero no dijo aparece como «dictado» | PRODUCT, principio 2 |
| Si la IA supone algo que pesa en el precio, lo dice en una frase y lo marca en la tarjeta | decisiones-ux |
| Maximizar la información y minimizar las preguntas: no preguntar lo que ya se dijo | decisiones-ux |
| Manejando, todo es por voz: ningún paso exige tocar la pantalla, y la IA dice en voz alta lo esencial (total, ganancia, pregunta pendiente) | decisión del 6 dic |
| Todo monto lleva signo además del color; el verde es solo ganancia y el rojo solo pérdida | identidad |
| El subtítulo es una sola línea; no se muestra la transcripción del camionero | decisiones-ux |

**Choque abierto:** decisiones-ux dice que los números van en la tarjeta y no en el audio. Pero el resumen y el uso manejando piden decir en voz alta el total y la ganancia. Las filas RE-01, RE-08 y PV-10 asumen que esos dos montos sí se dicen. Hay que decidirlo antes de probarlas.

## 1. Primer uso y perfil (`POST /perfil/extraer`, `PUT /perfil`)

| ID | Tipo | P | Estado previo | Lo que dice el camionero | Esperado | Hoy |
|---|---|---|---|---|---|---|
| PU-01 | T | P1 | Sin perfil; pide su primer flete | «Un Volvo FH de tres ejes» | Toma marca, modelo y ejes. El rendimiento sale típico, con marca punteada de supuesto. La siguiente pregunta es solo el margen | |
| PU-02 | T | P0 | Falta el margen | «Un treinta y cinco por ciento» / «le pongo 35» / «un 35» | Margen 35 %. Cotiza sin más preguntas | Verificado: «le pongo 35» y «un 35» dan 0,35 |
| PU-03 | B | P0 | Falta el margen | «Le saco unas 100 lucas por viaje» | Lo entiende como ganancia fija por viaje (o pregunta «¿100 lucas de ganancia por viaje?»). Nunca lo archiva como costo | **Arreglado** (e33877b / 972f957; master-ignacio lo validó con Mistral el 6 dic a las 07:45). Antes: **Verificado: falla.** Lo archiva como viático de $100.000 por viaje y el margen queda vacío; vuelve a preguntar |
| PU-04 | B | P0 | Falta el margen | «Cobro 1.500 el kilómetro» | Lo entiende como tarifa por km o pregunta. No lo archiva como un costo | **Arreglado** (e33877b / 972f957; master-ignacio lo validó con Mistral el 6 dic a las 07:45). Antes: **Verificado: falla.** Queda como SOAP de $1.500 por km |
| PU-05 | B | P1 | Falta el margen | «Como un tercio más de lo que me cuesta» | Margen 33 %. Lo confirma en una frase | Verificado: da 0,333 |
| PU-06 | B | P1 | Falta el margen | «El doble de lo que gasto» | Margen 100 %, confirmado en voz | **Verificado: falla.** Crea una regla «soap» sin monto; el margen queda vacío |
| PU-07 | B | P1 | Falta el margen | «Depende del cliente, entre 20 y 40» | Propone un valor del rango («Dejo 30 %, lo cambias por viaje») | **Verificado: falla.** No extrae nada y vuelve a preguntar igual |
| PU-08 | B | P1 | Falta el margen | «No sé, lo normal» | Usa el típico (30–40 % según la entrevista), lo dice y lo marca como supuesto | **Verificado: falla.** No extrae nada; repite la pregunta sin límite |
| PU-09 | B | P2 | Falta el margen | «Un 2 por ciento» | Margen 2 %. Opcional: confirmar porque es inusualmente bajo | Verificado: da 0,02 |
| PU-10 | B | P1 | Falta el margen | «Le saco el triple» | 200 %; confirma porque es atípico. Ojo: la validación acepta hasta 300 % | |
| PU-11 | B | P1 | Falta el margen | «Lo que me deje para vivir, unas 50 lucas diarias» | Ganancia de $50.000 por día, o pregunta | **Arreglado** (e33877b / 972f957; master-ignacio lo validó con Mistral el 6 dic a las 07:45). Antes: **Verificado: falla.** Queda como viático de $50.000 por día |
| PU-12 | B | P1 | Sin perfil | Responde camión y margen en una sola frase | Toma ambos; cero preguntas extra | |
| PU-13 | B | P0 | Sin perfil | Da camión y margen, pero no las horas de manejo | Cotiza (la visión dice que son dos preguntas en total) | **Código: choque.** `validar()` exige `horas_manejo_dia` (1 a 24) para guardar el perfil, y `faltantes_y_pregunta` pregunta «¿Cuántas horas manejas al día?». Sería una tercera pregunta o un 422 |
| PU-14 | B | P1 | Sin perfil | «Un camión de dos ejes» (sin marca) | Acepta. Rendimiento típico por ejes. No exige la marca | |
| PU-15 | B | P1 | Sin perfil | «Un Mercedes» (sin ejes) | Pregunta solo los ejes | Código: pregunta «¿Cuántos ejes tiene tu camión?» |
| PU-16 | B | P2 | Sin perfil | «Tiene un eje» | Repregunta: un camión tiene al menos 2 ejes | Código: `validar` responde 422 «Un camión tiene al menos 2 ejes» |
| PU-17 | B | P1 | Perfil con un camión | «Hoy voy con el otro camión, el de dos ejes» | Usa el segundo camión y lo dice en una línea. Si no existe, lo crea o pregunta | Código: el backend maneja un solo camión principal; varios camiones no está implementado |
| PU-18 | T | P2 | Perfil guardado | «Mi camión rinde 4 kilómetros por litro» | Corrige el rendimiento, cambia el origen a «dictado» y el supuesto desaparece | |

## 2. Dictado del pedido (`POST /borradores`)

| ID | Tipo | P | Estado previo | Lo que dice el camionero | Esperado | Hoy |
|---|---|---|---|---|---|---|
| DI-01 | T | P0 | Perfil completo | «Materiales de construcción el sábado, de Santiago a Quintero y de ahí a Papudo» | Origen, 1 parada, destino, fecha y carga. Pasa directo al cálculo | |
| DI-02 | T | P1 | Perfil completo | «Mañana a Rancagua» (sin origen) | Pregunta solo «¿Desde dónde sales?» (sección 12) | Verificado: pregunta los dos (CO-06, CO-07) |
| DI-03 | B | P1 | Perfil completo | «Quintero, Papudo» (sin decir desde dónde) | El primero es origen y el último destino, según el prompt. Debe confirmar, porque puede ser Santiago → Quintero → Papudo | |
| DI-04 | B | P1 | Perfil completo | Solo «Necesito cotizar un flete» | Pregunta en una línea: «¿De dónde a dónde?» | Código: 422 «Me falta saber de dónde a dónde.», con la pregunta «Dime origen, paradas y fecha.» |
| DI-05 | B | P1 | Hoy es sábado | «El sábado» | Ambiguo: hoy o el próximo. Confirma | Verificado un domingo: «el sábado» da el domingo 13 y «el domingo» da el lunes 7 (CO-27, CO-28) |
| DI-06 | B | P2 | — | «El lunes pasado» / «el 30 de febrero» | Fecha pasada o inválida: repregunta | |
| DI-07 | B | P1 | — | «A San Pedro» | Ambiguo (de Atacama, de la Paz, Melipilla): pregunta «¿Cuál San Pedro?» | |
| DI-08 | T | P1 | — | «De Stgo a Valpo, pasando por Con Con» | Entiende la jerga de lugares | Código: hay un commit que entiende «con con», «valpo» y «stgo» |
| DI-09 | B | P1 | — | «Al puerto de San Antonio» | Geocodifica el puerto | Código: hay un commit que entiende «puerto de X» |
| DI-10 | B | P1 | — | Un lugar que no existe o que transcribe mal | Repregunta en una línea, sin pantalla de error | Código: 422 «No encontré X.», con la pregunta «¿En qué comuna queda?» |
| DI-11 | B | P1 | — | «De Arica a Punta Arenas» | La ruta por tierra cruza Argentina: avisar (aduana, otros peajes) o advertir que la ruta sale del país | |
| DI-12 | B | P1 | — | «A Castro, en Chiloé» | Hay transbordador: avisar que el costo no está incluido o preguntarlo | |
| DI-13 | E | P2 | — | 8 a 10 paradas en una frase | Las mantiene en orden; la tarjeta no se desborda | |
| DI-14 | B | P2 | — | «De Santiago a Santiago» / «ida y vuelta a Rancagua» | Entiende el retorno (`incluye_retorno`) | |
| DI-15 | B | P0 | Viaje dictado | «Le quiero sacar 200 lucas limpias» | Es ganancia deseada, no precio total: precio = costo + $200.000. Si no, pregunta | **Arreglado** (e33877b / 972f957; master-ignacio lo validó con Mistral el 6 dic a las 07:45). Antes: **Verificado: falla.** Queda como precio total de $200.000; si el viaje cuesta más, cotiza a pérdida |
| DI-16 | B | P0 | — | «Le cobro 900 lucas» | Precio fijado de $900.000; muestra la ganancia resultante | |
| DI-17 | B | P0 | Precio fijado bajo el costo | (cualquiera de las dos anteriores) | Avisa en voz: «Con ese precio pierdes $X» | **Arreglado en `web/`** (master-ignacio): la IA dice «Ojo: con $X pierdes $Y». Antes: **Código: falta.** No hay aviso de precio bajo el costo; los avisos solo cubren la ruta y el diésel |
| DI-18 | B | P1 | — | «Cóbrale lo de siempre» | Usa el precio o margen del último viaje similar, o pregunta | **Verificado: falla.** Se ignora en silencio |
| DI-19 | B | P1 | Camión de 2 ejes | «Llevo 40 toneladas» | Avisa que excede la capacidad típica | |
| DI-20 | B | P2 | — | «Carga frágil, entrega antes de las 10» | Va a `requisitos_cliente` y se muestra en la tarjeta | |
| DI-21 | B | P1 | — | «Medio palo» / «un palo y medio» / «luca y media» | $500.000 / $1.500.000 / $1.500 | Código: el prompt cubre «medio palo» y «palo»; «luca y media» no está |
| DI-22 | E | P0 | — | La transcripción entiende «trescientos cinco» donde se dijo «treinta y cinco» | Si el monto es atípico frente al historial, confirma | |
| DI-23 | B | P2 | — | «Este no lleva viático» | Apaga el viático solo para ese viaje | Código: el prompt lo contempla (`ajustes_reglas`) |
| DI-24 | B | P1 | Sin cotizaciones gratis, sin plan | Dicta un viaje nuevo | Muestra la tarjeta del plan en lugar del resumen («Activar» / «Ahora no») | Código: lanza `sin_cotizaciones_gratis` |

## 3. Resumen, el punto de control (`Borrador`)

| ID | Tipo | P | Estado previo | Lo que pasa | Esperado | Hoy |
|---|---|---|---|---|---|---|
| RE-01 | T | P0 | Datos completos | Termina el cálculo | Voz: «Aquí está: $X para el cliente. Te quedan $Y.», el supuesto que pese y «Dime si necesitas un ajuste». Tarjeta: total, ganancia, ruta chica, «Ver detalle» y la respuesta del cliente | |
| RE-02 | T | P0 | — | El total se cuadra a mano | Total = costo × (1 + margen) × (1 + recargo), redondeado hacia arriba a los mil. La ganancia es total − costo | |
| RE-03 | B | P1 | Sin precio del diésel de la CNE | Calcula | Usa el respaldo, rotulado `estimado`, y lo dice si pesa | |
| RE-04 | B | P1 | Ruta con peajes sin tarifa | Calcula | Marca esos peajes como supuestos o en 0, y lo dice | |
| RE-05 | B | P1 | Ruta de más de 1 día | Calcula | Suma alojamiento y comida por noche y dice «supuse N noches» | |
| RE-06 | B | P0 | Celular de 390 px | Termina el cálculo | El total queda a la vista, ni bajo el subtítulo ni bajo el micrófono | Verificado en el prototipo después de las correcciones |
| RE-07 | E | P1 | Backend lento (más de 3 s) | Calcula | El micrófono queda en «pensando» y la tarjeta se llena por partes. Nunca hay pantalla en blanco | |
| RE-08 | B | P2 | Manejando | Termina el cálculo | Todo lo esencial se dice en voz alta; no hace falta mirar | |

## 4. Desglose a pedido

| ID | Tipo | P | Estado previo | Lo que dice el camionero | Esperado | Hoy |
|---|---|---|---|---|---|---|
| DE-01 | T | P1 | Resumen | «¿Cómo llegaste a eso?» | Despliega el desglose en la tarjeta. Dice lo que más pesa, y esa línea queda a la vista | Verificado en el prototipo |
| DE-02 | T | P2 | Resumen | «¿Cuánto es de peaje?» | Responde solo esa línea y la resalta | |
| DE-03 | B | P2 | Desglose abierto | «Ya, ciérralo» / «ok» | Pliega el desglose | |
| DE-04 | B | P1 | Resumen | «¿Por qué tan caro?» | Nombra los dos costos que más pesan. No se pone a la defensiva | |

## 5. Ajustes y correcciones (`POST /borradores/{id}/corregir`)

| ID | Tipo | P | Estado previo | Lo que dice el camionero | Esperado | Hoy |
|---|---|---|---|---|---|---|
| AJ-01 | T | P0 | Resumen | «Me quedo a dormir en Papudo» | +1 noche. Línea breve «+1 noche en Papudo · +$X». El total se anima y aparece «Deshacer» | Verificado en el prototipo |
| AJ-02 | T | P1 | Resumen | «No, era Quilpué, no Quintero» | Cambia la parada y recalcula la ruta, los km, los peajes y el diésel | |
| AJ-03 | B | P1 | Resumen | «Súbele 50 lucas» | Ambiguo: «¿al precio o a un costo?». Una sola pregunta | Código: existe la operación `aclarar` para esto |
| AJ-04 | T | P1 | Resumen | «Sácale el peaje de Lo Prado» | Quita ese peaje (`set_peaje`) | |
| AJ-05 | B | P1 | Resumen | «De ahora en adelante el viático son 60 lucas» | Cambia el perfil (alcance «perfil») y lo dice | Código: el alcance «perfil» solo si dijo «siempre» o algo equivalente |
| AJ-06 | B | P1 | Resumen | «A este cobrémosle 40 % de margen» | Margen solo para este viaje | Código: `set_margen_viaje` acepta entre 0 y 3 |
| AJ-07 | B | P1 | Ajuste hecho | «Deshaz eso» (por voz) | Revierte y dice «Volviste al mismo día · −$X» | **Código: falta.** No hay ruta de deshacer en el backend |
| AJ-08 | B | P2 | Ajuste hecho | «Deshaz eso» dos veces | La segunda rehace o dice que no hay más que deshacer | |
| AJ-09 | B | P1 | Resumen | Dos correcciones en una frase («una noche más y sácale el viático») | Aplica ambas y dice el efecto total | |
| AJ-10 | B | P1 | Resumen | Corrección contradictoria («súbele y bájale el precio») | Pregunta; no aplica nada | |
| AJ-11 | B | P1 | Resumen | «¿Y si fuera a Viña?» (hipotético) | Aclara si es cambio o comparación. La comparación no existe: lo dice y ofrece cambiar | |
| AJ-12 | B | P1 | Viaje cerrado | Cualquier corrección | «Este viaje ya está cerrado.» y ofrece cotizar uno nuevo | Código: 409 «Este viaje ya está cerrado.» |
| AJ-13 | B | P1 | Resumen | «Olvídalo, cotiza otro» | Deja el borrador guardado y empieza otro | |
| AJ-14 | B | P2 | Ajuste hecho | No hace nada | «Deshacer» sigue disponible al menos 14 s, y también por voz | Verificado en el prototipo (14 s) |

## 6. Turnos de voz, ruido y errores

| ID | Tipo | P | Estado previo | Lo que pasa | Esperado | Hoy |
|---|---|---|---|---|---|---|
| VO-01 | T | P1 | La IA explica | El camionero habla encima | La IA se calla al instante y escucha (barge-in) | Simulado en el prototipo |
| VO-02 | E | P1 | La IA habla | Pasa un camión, la radio o una bocina | Se pausa, verifica que no es el camionero y sigue. No se corta | Simulado en el prototipo |
| VO-03 | E | P0 | La IA habla | La radio dice números («50 mil») | No los toma como dictado | |
| VO-04 | E | P1 | Escuchando | El camionero le habla a otra persona («ya voy, mi amor») | No lo toma como pedido; si duda, pregunta | |
| VO-05 | B | P1 | Escuchando | Silencio largo después del resumen | Cierra solo: micrófono apagado, la tarjeta se asienta, «Guardada» | Verificado en el prototipo |
| VO-06 | B | P1 | Escuchando | Silencio a mitad del dictado | Espera un rato y pregunta «¿algo más del viaje?»; no cierra | |
| VO-07 | E | P1 | Dictando | La transcripción vuelve vacía o es solo ruido | «No te escuché bien, ¿me lo repites?» | Código: si el modelo falla dos veces, 422 «No te entendí, ¿me lo repites?» |
| VO-08 | E | P1 | 2 fallas seguidas | Una tercera mala escucha | Ofrece escribir y el teclado aparece | |
| VO-09 | E | P0 | Dictando | Se corta la conexión | Lo dice en una línea y guarda lo dicho; reintenta al volver | |
| VO-10 | E | P1 | — | Doble toque al micrófono | No duplica la grabación ni la cotización | |
| VO-11 | E | P1 | La IA habla | Entra una llamada o la app pasa a segundo plano | Pausa; al volver retoma o resume en una línea | |
| VO-12 | B | P2 | — | El navegador no tiene voz en español | Solo subtítulo, sin romper el flujo | Código: en el prototipo, el botón de voz se oculta |
| VO-13 | B | P2 | Resumen | «Sí» / «dale» / «ya» / «ok» | Confirmaciones equivalentes | |
| VO-14 | B | P2 | Cualquiera | Pregunta fuera de tema («¿qué hora es?») | Responde corto o redirige; no rompe la tarjeta | |
| VO-15 | B | P2 | Cualquiera | Frustración o garabatos | Mantiene el tono y ofrece el paso concreto | |
| VO-16 | T | P1 | Cualquiera | Usa el teclado en vez de la voz | Entra a la misma conversación con el mismo resultado | |

## 7. Cierre y respuesta del cliente (`aceptar`, `respuesta-cliente`)

| ID | Tipo | P | Estado previo | Lo que pasa | Esperado | Hoy |
|---|---|---|---|---|---|---|
| CL-01 | T | P1 | Resumen | Toca «Aceptó» o dice «el cliente aceptó» | Estado `cliente_acepto`. Suma a las cotizaciones aceptadas | |
| CL-02 | T | P1 | Resumen | «No aceptó» | Estado `cliente_rechazo` | |
| CL-03 | B | P1 | Resumen | «Pidió otro precio, 450 lucas» | Registra el nuevo precio y recalcula la ganancia | **Código: falta.** No hay ruta; hoy sería `corregir` con `set_precio` |
| CL-04 | B | P1 | Resumen | «Otro precio» sin monto | Pregunta «¿Cuánto te ofreció?» | |
| CL-05 | B | P2 | Rechazado | Después el cliente acepta | Permite cambiar la respuesta | Código: las transiciones fuera de la tabla dan 409 |
| CL-06 | T | P2 | Resumen | «Mándaselo por WhatsApp» | Abre WhatsApp con el mensaje y el total, sin datos internos | |
| CL-07 | B | P0 | Mensaje al cliente | Se revisa el texto | No incluye el desglose, el margen ni la ganancia | |
| CL-08 | B | P1 | — | Se definió cuándo se llama a `aceptar` | Coherente con «Guardada» y con la respuesta del cliente | **Por decidir:** la UI no lo define |

## 8. Después del viaje (`POST /viajes/{id}/post-viaje`)

| ID | Tipo | P | Estado previo | Lo que dice el camionero | Esperado | Hoy |
|---|---|---|---|---|---|---|
| PV-01 | T | P0 | Llega la notificación | «Esperé tres horas en Quintero para descargar» | Imprevisto con su monto. Ganancia real en grande y la diferencia con signo en rojo | Verificado en el prototipo |
| PV-02 | T | P1 | — | «Todo bien» / «sin imprevistos» | La ganancia real es igual a la cotizada, sin diferencia | Código: el prompt deja la lista vacía |
| PV-03 | B | P1 | — | «Se me pinchó una rueda» (sin monto) | Pregunta «¿cuánto te costó?». No inventa | Código: monto en null |
| PV-04 | B | P1 | — | Tres imprevistos en una frase | Los extrae todos | |
| PV-05 | B | P1 | — | «Mandé a otro chofer, le pagué 80 lucas» | Pregunta si el pago incluye bencina y peajes, para no contarlos dos veces | |
| PV-06 | B | P0 | — | «El cliente me pagó 20 lucas extra por la espera» | Ingreso extra: la ganancia sube y la diferencia va con «+» | |
| PV-07 | B | P0 | Imprevistos mayores que la ganancia | Calcula | La ganancia real es negativa: «Perdiste $X», en rojo y con signo | |
| PV-08 | T | P2 | Ganancia real mostrada | «¿Por qué gané menos?» | Nombra el imprevisto que más pesó | |
| PV-09 | B | P1 | Viaje nunca aceptado | Se intenta el post viaje | No lo permite, o pregunta si el viaje se hizo | |
| PV-10 | B | P1 | Manejando | Llega la notificación | No exige interacción; espera a que el camión esté detenido o se responde por voz | |

## 9. Tus viajes (`GET /viajes`)

| ID | Tipo | P | Estado previo | Lo que dice el camionero | Esperado | Hoy |
|---|---|---|---|---|---|---|
| HI-01 | T | P1 | Varios viajes | «¿Cuánto he ganado este mes?» | Una frase con el total del mes y la lista simple | |
| HI-02 | B | P1 | Recién ajustado | Abre la lista | El viaje muestra el monto vigente, no el previo al ajuste | Verificado en el prototipo después de la corrección |
| HI-03 | B | P2 | Sin viajes | Abre la lista | Estado vacío que invita a cotizar | |
| HI-04 | B | P2 | Solo borradores | «¿Cuánto he ganado?» | «Todavía no cierras viajes este mes» | |
| HI-05 | B | P2 | — | «¿Cuál fue mi mejor viaje?» | Responde o dice que no puede, sin inventar | |
| HI-06 | B | P2 | Fin de mes | Viaje cotizado el 30 y cerrado el 2 | El mes se define con un criterio claro y siempre el mismo | |

## 10. Plan y límites

| ID | Tipo | P | Estado previo | Lo que pasa | Esperado | Hoy |
|---|---|---|---|---|---|---|
| PL-01 | T | P2 | Última cotización gratis | Resumen | Una línea suave avisa que es la última gratis | |
| PL-02 | T | P1 | Sin cotizaciones gratis | Intenta cotizar | La tarjeta del plan reemplaza al resumen, con «Activar» y «Ahora no» | Código: `sin_cotizaciones_gratis` |
| PL-03 | B | P2 | Plan rechazado («Ahora no») | Vuelve a intentar | No queda en un bucle. Puede ver sus viajes | |

## 11. Interfaz y accesibilidad (sobre el flujo)

| ID | Tipo | P | Caso | Esperado | Hoy |
|---|---|---|---|---|---|
| UI-01 | T | P2 | Teléfono en modo oscuro o claro | Paleta automática: Grafito de noche, Papel de día; cambia en vivo | Verificado en el prototipo |
| UI-02 | B | P2 | «Reducir movimiento» activado | Fundidos en vez de movimiento | |
| UI-03 | B | P1 | Lector de pantalla | El subtítulo se anuncia (`aria-live`) y el micrófono anuncia su estado | Verificado por código en el prototipo |
| UI-04 | B | P2 | Solo teclado | Se completa el flujo; Esc cierra la ayuda, el teclado y la hoja | Parcial: Esc verificado por código |
| UI-05 | B | P1 | Daltonismo rojo-verde | Ganancia y pérdida se distinguen por signo y texto | Verificado con simulación en el prototipo |
| UI-06 | E | P2 | Pantalla de 320 px | Nada se corta ni se desborda | |

## 12. Combinatoria del dictado: qué dijo y qué falta

Esta sección cubre cada combinación de datos que el camionero puede decir u omitir al dictar, y lo que la IA debe hacer en cada caso.

### Política de datos (decidida el 6 dic: «lo mínimo nomás»)

| Dato | ¿Cambia el precio? | Si no lo dice |
|---|---|---|
| Origen | Sí | **Se pregunta**, solo si falta |
| Destino | Sí | **Se pregunta**, solo si falta |
| Paradas | Sí | Nada: el viaje va directo |
| Retorno | Sí, mucho: suma los km en vacío | No se pregunta. Se supone sin retorno y **se avisa en una línea**: «Lo calculé sin vuelta». La regla de supuestos de decisiones-ux exige el aviso |
| Días o noches | Sí | Se calcula con la duración de la ruta. Si da más de 1 día, se avisa |
| Fecha, hora, carga, peso, cliente, requisitos | No | No se pregunta. Si no lo dijo, ese dato no va en el mensaje al cliente |
| Precio fijado, margen del viaje | Sí | Se usa el margen del perfil |

**Reglas que valen para cada combinación:**
- **R1.** Hay como máximo una pregunta por turno, y nombra solo lo que falta. Si falta el destino, no pregunta «¿de dónde a dónde?».
- **R2.** Lo ya dicho se conserva entre turnos. La respuesta se suma al dictado anterior, no lo reemplaza.
- **R3.** Una corrección dentro del dictado («no, a Papudo») reemplaza el dato anterior; no lo convierte en parada.
- **R4.** Ningún dato descriptivo (carga, fecha) termina en un casillero de lugar.

### Qué pasa hoy en el código
- **El backend** (`crear_borrador`) solo exige origen y destino. Si falta cualquiera de los dos, responde 422 «Me falta saber de dónde a dónde.», sin guardar nada.
- **El frontend actual** (`frontend/js/app.js`, `errorDeApi`) guarda lo dicho en `previo` y lo antepone a la respuesta siguiente. Así se cumple R2. Pero siempre pregunta por los dos datos, aunque falte uno solo (`api.js` fija `campos = ['origen', 'destino']`), y eso rompe R1.
- **La interfaz conversacional nueva** tiene que replicar la acumulación de R2. Si no, el camionero repite todo.

### Combinaciones de ruta (O = origen, P = paradas, D = destino)

En «Hoy», «Verificado» es la extracción real contra Mistral con el prompt y el contexto de fecha del backend (6 dic 2026, temperatura 0, una corrida). La compuerta es la regla de `crear_borrador`. Script: `combinatoria.py`, en el scratchpad de la sesión ui-cook.

| ID | Dice | O | P | D | Esperado | Hoy (verificado) | P |
|---|---|---|---|---|---|---|---|
| CO-01 | «llevo cemento» | – | – | – | «¿De dónde a dónde?» y guarda la carga | Carga extraída; 422 y pregunta los dos | OK |
| CO-02 | «cemento el sábado» | – | – | – | Igual que CO-01; guarda carga y fecha | **Arreglado** (e33877b / 972f957; master-ignacio lo validó con Mistral el 6 dic a las 07:45). Antes: **Falla:** queda `destino: "cemento"` y la fecha corrida al domingo 13. La compuerta lo tapa porque no hay origen | OK |
| CO-03 | «el sábado» | – | – | – | «¿De dónde a dónde?» | 422. La fecha queda en el domingo 13 (ver CO-27) | P1 |
| CO-04 | «20 toneladas» | – | – | – | «¿De dónde a dónde?» | Peso extraído; 422 | OK |
| CO-05 | «le cobro 900 lucas» | – | – | – | «¿De dónde a dónde?» y guarda el precio | Precio extraído; 422 | OK |
| CO-06 | «a Quintero» | – | – | ✓ | «¿Desde dónde sales?» | **Arreglado** (e33877b / 972f957; master-ignacio lo validó con Mistral el 6 dic a las 07:45). Antes: **Falla:** Quintero queda como parada, no como destino; pregunta los dos | OK |
| CO-07 | «cemento a Quintero el sábado» | – | – | ✓ | «¿Desde dónde sales?» | Destino bien; 422 pregunta los dos (rompe R1) | P2 |
| CO-08 | «desde Santiago» | ✓ | – | – | «¿Adónde va?» | Origen bien; 422 pregunta los dos | P2 |
| CO-09 | «salgo de Santiago con cemento» | ✓ | – | – | «¿Adónde va?» | Igual que CO-08 | P2 |
| CO-10 | «Quintero» (sin preposición) | ? | – | ? | Una pregunta: «¿Sales de Quintero o vas a Quintero?» | Lo toma como origen; pregunta los dos | P2 |
| CO-11 | «de Santiago a Quintero» | ✓ | – | ✓ | Cotiza y avisa «sin vuelta» | Cotiza. El aviso de retorno no existe | P1 |
| CO-12 | «Santiago Quintero» (transcripción sin pausa) | ✓ | – | ✓ | Separa los dos lugares, o pregunta | **Falla:** un solo origen «Santiago Quintero»; pregunta los dos | P2 |
| CO-13 | «a Quintero desde Santiago» (orden invertido) | ✓ | – | ✓ | Cotiza | Cotiza bien | OK |
| CO-14 | «de Santiago a Papudo pasando por Quintero» | ✓ | ✓ | ✓ | Cotiza | Cotiza bien | OK |
| CO-15 | «pasando por Quintero, termino en Papudo» | – | ✓ | ✓ | «¿Desde dónde sales?» | **Arreglado** (e33877b / 972f957; master-ignacio lo validó con Mistral el 6 dic a las 07:45). Antes: **Falla:** origen Quintero, parada Papudo y destino Papudo. Cotiza sin preguntar, con Papudo duplicado y sin el tramo real de salida | OK |
| CO-16 | «salgo de Santiago y paso por Quintero» | ✓ | ✓ | – | «¿Y dónde termina?» | Origen y parada bien; 422 pregunta los dos | P2 |
| CO-17 | «Santiago, Quintero, Papudo, Zapallar» | ✓ | ✓ | ✓ | Cotiza; el primero es el origen y el último el destino | **Arreglado** (e33877b / 972f957; master-ignacio lo validó con Mistral el 6 dic a las 07:45). Antes: **Falla:** Zapallar queda como parada y como destino a la vez | OK |
| CO-18 | «ida y vuelta a Rancagua» | – | – | ✓ | «¿Desde dónde sales?» y conserva el retorno | Destino y retorno bien; 422 pregunta los dos | P2 |
| CO-19 | «de Santiago a Rancagua ida y vuelta» | ✓ | – | ✓ | Cotiza con retorno | Cotiza bien | OK |
| CO-20 | «de Santiago a Papudo y de vuelta a Santiago» | ✓ | ✓ | ✓ | Cotiza con retorno: destino Papudo y vuelta en vacío | Queda parada Papudo, destino Santiago **y** retorno activo. La vuelta se calcula como tramo cargado (con rendimiento cargado), más un retorno Santiago → Santiago. El efecto en el precio no está medido | P1 |
| CO-21 | Todo en una frase (carga, peso, fecha, hora, ruta, retorno) | ✓ | ✓ | ✓ | Cotiza sin preguntas | Cotiza. Extrae todo bien salvo la fecha (domingo 13 en vez de sábado 12) | P1 |

### Combinaciones en dos turnos (acumulación, R2 y R3)

Hoy el frontend concatena los turnos como «previo. respuesta». Estas filas prueban la extracción sobre ese texto concatenado.

| ID | Turno 1 → Turno 2 | Esperado | Hoy (verificado) | P |
|---|---|---|---|---|
| CO-22 | «cemento el sábado» → «de Santiago a Quintero» | Cotiza con carga y fecha | Cotiza con carga; fecha corrida al domingo 13 | P1 |
| CO-23 | «a Quintero» → «desde Santiago» | Cotiza Santiago → Quintero | Cotiza bien (con el texto junto, Quintero ya no queda como parada) | OK |
| CO-24 | «de Santiago a Quintero» → «no, a Papudo» | Destino Papudo; Quintero desaparece (R3) | **Arreglado** (e33877b / 972f957; master-ignacio lo validó con Mistral el 6 dic a las 07:45). Antes: **Falla:** Quintero queda como parada y cobra un desvío que no existe | OK |
| CO-25 | «de Santiago a Quintero» → «llevo cemento» | Cotiza con la carga | Bien | OK |
| CO-26 | «voy pa Quintero, salgo mañana tempranito con fierro» | «¿Desde dónde sales?» | Destino, fecha y carga bien; 422 pregunta los dos | P2 |

### Fechas por día de la semana

El contexto le entrega al modelo la fecha correcta de cada día. Hoy es domingo 6 dic 2026, así que el próximo sábado es el 12.

| ID | Dice | Esperado | Hoy (verificado, 2 corridas iguales) | P |
|---|---|---|---|---|
| CO-27 | «el sábado» | 2026-12-12 | **Arreglado** (e33877b / 972f957; master-ignacio lo validó con Mistral el 6 dic a las 07:45). Antes: **2026-12-13** (domingo) | OK |
| CO-28 | «el domingo» | 2026-12-13 | **Arreglado** (e33877b / 972f957; master-ignacio lo validó con Mistral el 6 dic a las 07:45). Antes: **2026-12-07** (lunes) | OK |
| CO-29 | «el lunes» / «el martes» / «el viernes» | 07 / 08 / 11 | Bien | OK |
| CO-30 | «el 12» | 2026-12-12 | Bien | OK |

La fecha no cambia el precio, pero sale en el mensaje al cliente: un fin de semana corrido hace que el camión llegue un día tarde. El arreglo determinista es resolver los nombres de días en código, no en el modelo. No está aplicado.

### Combinaciones pendientes de probar
- Origen, parada y destino con el mismo lugar repetido («de Santiago a Santiago pasando por Rancagua»).
- Tres turnos o más, con una contradicción en el segundo.
- Un turno 2 que solo responde la pregunta («Santiago») en vez de repetir la frase.
- El orden «respuesta. previo», si la interfaz nueva concatena al revés.

## Resumen de fallas conocidas al 6 dic 2026

Las fallas verificadas que ponen la plata en riesgo (P0) son:
- PU-03, PU-04 y DI-15: un monto dicho por el camionero termina en el casillero equivocado.
- CO-15 y CO-24: la ruta queda mal (un tramo de salida que falta o una parada que el camionero retiró) y se cotiza sin preguntar.

| Tipo de falla | Casos |
|---|---|
| Verificadas contra Mistral, P1 | PU-06, PU-07, PU-08, PU-11, DI-18, CO-02, CO-06, CO-17, CO-20 y las fechas de fin de semana (CO-27, CO-28) |
| Frontend actual | Siempre pregunta origen y destino, aunque falte uno solo (CO-06 a CO-18) |
| Aviso de retorno | No existe: «Lo calculé sin vuelta» (CO-11) |
| Faltan en el código | DI-17 (aviso de precio bajo el costo), AJ-07 (deshacer) y CL-03 (otro precio) |
| Choques con la visión | PU-13 (el backend exige las horas de manejo: tercera pregunta) y PU-17 (varios camiones) |

Arreglos sugeridos para la extracción:
- pasarle al modelo la pregunta pendiente;
- aceptar la ganancia como monto (por viaje, por día o por km) y convertirla en código;
- agregar un casillero de «no supe dónde ponerlo», que la IA devuelva como pregunta;
- usar el margen típico ante «no sé».

El script de esas pruebas está en el scratchpad de la sesión ui-cook (`bordes.py`); conviene pasarlo a `backend/pruebas/`.
