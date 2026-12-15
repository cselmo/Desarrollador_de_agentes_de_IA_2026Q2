# Informe — TP Final Integrador

> Plantilla con las secciones que pide la consigna. Reemplazar cada bloque por el contenido real, con números.

## Arquitectura

TODO: diagrama (Mermaid) del sistema y del grafo, y una descripción breve de cada componente.

## 1. Decisiones de modelo

TODO: modelos de generación y de embeddings, y por qué (calidad, costo, latencia, privacidad, idioma del corpus).

## 2. Dataset de evaluación

TODO: cómo `ingest.py` genera las preguntas single-chunk y multi-chunk (prompt, modelo, cómo se eligen los chunks, qué se descartó en la revisión); cómo se diseñaron las preguntas fijas; cuántas hay de cada tipo; cómo se separaron calibración y prueba.

## 3. Métricas

TODO: resultados de `evaluar.py` y cómo se calcularon. Si hay LLM como juez: cuál y cómo se controlaron sus sesgos.

## 4. Performance inicial (baseline)

TODO: números concretos, con intervalos bootstrap.

## 5. Mejoras

TODO: diagnóstico de fallas por etapa → técnica aplicada → re-medición. Comparación antes/después con el intervalo bootstrap pareado de la diferencia.

## 6. Flujo agéntico

TODO: diagrama del grafo, diseño de las herramientas, tasa de éxito y pass^k.

## 7. Seguridad

TODO: tasa de éxito de ataques con y sin defensas; calidad de las respuestas legítimas con y sin defensas.

| # | Control | Dónde está implementado (o por qué no aplica) |
|---|---|---|
| 1 | Reglas en el system prompt; evidencia, `prompt` y `history` delimitados y marcados | |
| 2 | Salida saneada: enlaces e imágenes solo de dominios permitidos | |
| 3 | Citas `[n]` validadas contra la evidencia | |
| 4 | System prompt sin secretos | |
| 5 | Usuario fijado por la API key; herramientas que autorizan en el código | |
| 6 | Límite de pasos y de repeticiones en el loop de herramientas | |
| 7 | Contrato validado: tipos, roles permitidos, tamaños máximos | |
| 8 | Credenciales solo por entorno: fuera del código, la imagen y los logs | |
| 9 | ASR medido con y sin defensas | |

## 8. Costos y latencia

TODO: con datos del registro de pedidos (`data/estado/pedidos.db`): costo por pregunta, latencia p50/p95 por etapa, proyección de costo mensual para un volumen supuesto.

## Riesgos y limitaciones

TODO.
