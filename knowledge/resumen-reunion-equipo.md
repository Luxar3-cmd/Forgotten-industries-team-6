# Reunión del equipo: definición del MVP

- Fecha: 5 dic 2026, 21:50–22:05 (hora de Chile)
- Fuente: Wispr Flow, reunión «Personalized Trucking Cost Estimator»
- Resumen automático de la transcripción: puede tener errores de reconocimiento.

## Resumen (generado por Wispr Flow)

Se definió el MVP: mockup web orientado a celular, con un solo botón de micrófono, para que camioneros independientes coticen por voz. Se acordó llamar al papá de un integrante, camionero, para validar factores de costo y disposición a pagar.

### Criterios de evaluación del proyecto
- Creatividad: alta personalización según lo que cada camionero quiera considerar, y transacción conversacional que usa la voz para levantar requisitos.
- Funcionalidad de principio a fin se evaluará después, en la presentación.
- Complejidad técnica estimada como media: hay piezas ya implementadas, pero el desafío es integrar varias fuentes de datos.
    - Rutas de Chile, ubicación y tarifas de peajes
    - Modelo de camión para autonomía y cantidad de ejes, clave para el perfil

### Perfil del camionero
- Se propuso un perfil en la app con datos del camión, cotizaciones anteriores y posiblemente varios camiones por camionero; hubo apoyo general.
- El LLM podría sugerir qué camión conviene por ruta (tiempo, gasto, comodidad), aunque la decisión siempre la toma el camionero.
- Se sugirió un resumen pequeño de cotizaciones pasadas en el perfil, ya que rutas pueden repetirse con distintas cargas.
- Idea inversa (camioneros viendo ofertas de empresas) ya existe, por ejemplo en licitaciones, incluso a personas naturales.

### Resumen del problema y alcance
- Problema: cotizar y planificar rutas es manual y engorroso (formularios, planillas) y no considera las necesidades de cada camionero.
- Solución: audio con necesidades más datos entrega alternativas con costos asociados y una ruta.
- Camioneros con contratos fijos con empresas quedan fuera del alcance; el foco son independientes.
- Pregunta abierta: cuántos camioneros independientes hay frente a regulares (cuota de mercado), o si el mercado es tan dinámico que no importa.

### Diseño del mockup
- Web en vez de app nativa porque todos tienen iPhone; la app móvil queda como trabajo futuro.
- Pantalla limpia: nombre de la empresa, un botón de micrófono y el resto en formato chat; colores probablemente verdes.
- El sistema muestra una tablita con el resumen de datos para confirmar; se debatió botón sí/no versus audio.
    - Propuesta: "sí" confirma; "no" activa el micrófono para corregir por voz
    - Un botón de audio solo para decir "está bien" sería excesivo
- Vista siguiente: resumen de la ruta con mapa y opción de exportar a Google Maps u otra app de navegación.

### Costos, fases y modelo de negocio
- En la práctica el camionero da solo un valor total por flete; la factura no lleva desglose, por eso el desglose es solo para él.
- Fase inicial: el camionero describe su modelo de costos (bencina, desgaste del vehículo, peajes, comida) y margen deseado.
- Fase post viaje: registrar imprevistos, como contratar un chofer, para mostrar la ganancia real; la idea es administrar todo el negocio con la app.
- Se propuso freemium con cotizaciones gratis y luego pago: se mencionaron cinco, y luego dos o tres.

### Decisiones tomadas
- El mockup será web y orientado a celular, ya que la interacción se centra en el micrófono.
- El desglose de costos es solo para el camionero, no para la empresa que cotiza.
