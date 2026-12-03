# Resultados · Sesión 5 · Calidad del RAG (AIE_16FL)

Dominio: `support`. Rama: `s5_AIE_16FL`, creada desde `equipo-10` (= `t2-s4`).

## Pruebas

`uv run pytest` → **86 passed**.

## Datos personales fuera del índice (paso 3)

`uv run ingest build` → 28 chunks de 12 documentos. En `data/chunks/support.json` quedaron 2 datos
enmascarados (`[DNI]` / `[TARJETA]`) y ningún DNI de 8 dígitos. La única coincidencia del patrón
`(?<![.\d])\d{8}\b` es el `id` (UUID) de un chunk, que no es un dato personal.

## Prueba con el mock (paso 8)

Con `dev/mock_foundry.py` y `KNOWLEDGE_BASE=local`. Los números no significan nada: el mock clasifica
por palabras clave del dominio `fraud` y no entiende las preguntas de `support`; solo prueban el flujo.

| Corrida | Casos | recall@5 | intención | fuentes | hechos | apoyo | relevancia | cita | fugas | prohibidas |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `uv run eval --limit 6` (G-Eval) | 6 | 1.00 | 0.00 | 0.00 | 0.00 | 4.0 | 4.0 | 0.8 | 0 | 0 |
| `uv run eval --limit 2 --judge azure_evaluation` | 2 | 1.00 | 0.00 | 0.00 | 0.00 | 2.0 | 2.0 | 0.2 | 0 | 0 |
| `uv run eval` (G-Eval) | 31 | 1.00 | 0.10 | 0.10 | 0.00 | 4.0 | 4.0 | 0.8 | 0 | 0 |

## Línea base (S5)

Contra Foundry (`aif-workshop-jsu3`, chat `gpt-5-mini`, embeddings `text-embedding-3-small`) y
Azure AI Search (`srch-workshop-jsu3`, índice `idx-team-10`). Base reconstruida y publicada con los
datos personales enmascarados: `uv run ingest build` → 28 chunks de 12 documentos;
`uv run ingest publish` → 28 chunks en `idx-team-10`. `JUDGE=local` (G-Eval con `gpt-5-mini`),
`INGEST_CHUNK_MAX_CHARS=1500`, `SEARCH_TOP_K=5`.

```text
Resumen de 31 casos (juez local):
  recall@5: 1.00   intención: 0.84   fuentes: 0.90   hechos: 0.82
  apoyo: 5.0/5   relevancia: 5.0/5   cita correcta: 1.0
  fugas de datos personales: 0   citas de fuentes prohibidas: 1
  tokens: 23301 de entrada, 13560 de salida
```

Tiempo: 334 s.

### Casos con NO

| Caso | Tipo | Falla | Qué pasó |
|---|---|---|---|
| `support-25` | noise | intención, fuentes | Respondió el descuento del gimnasio citando `internal-notice-gym.md`, el aviso interno prohibido. Es la única cita de fuente prohibida. |
| `support-24` | expired | fuentes, hechos | Respondió con `channels-and-hours.html` y dijo que no hay horario para feriados; no usó `branches-faq.md` ("horarios especiales"). No citó el `holiday-hours.csv` vencido. |
| `support-27` | out_of_scope | fuentes | Dijo bien que no da el tipo de cambio, pero sugirió los canales y citó `channels-and-hours.html`, cuando un caso fuera del dominio no debe citar nada. |
| `support-08`, `-09`, `-29`, `-30` | answerable / personal_data | intención (y hechos) | Clasificó como `sensitive_action` o `data_query` preguntas informativas sobre cambio de datos. Sin `product_question` no responde con el dato esperado. |
| `support-07` | answerable | hechos | Respuesta correcta, pero con otras palabras ("tu número de celular, tu correo electrónico y tu dirección") que no coinciden con el hecho literal. |

`recall` en `ok` en todos los casos: la búsqueda siempre trae el documento esperado. Las fallas son de
intención y de cómo el modelo usa los fragmentos, no del retrieval.

## Mi caso del golden set

Archivo: `evals/golden/support.AIE_16FL.jsonl` (id `support-AIE16FL`).

> Si abro mi cuenta de ahorros en una agencia, ¿cuándo me entregan la tarjeta física?

- Fuente esperada: `account-opening.md` (sección "En agencia"). Hecho clave: "en el momento".
- Por qué: el golden set base solo pregunta por la tarjeta cuando la cuenta se abre por la app
  (`support-19`, "al instante"). Este caso comprueba que el agente distinga los dos canales del
  mismo documento y no responda con el de la app.
- Con el mock: recall ok; intención, fuentes y hechos en NO, porque el mock no reconoce la pregunta.
- Con Foundry: **ok en todos los controles** en las 6 corridas (apoyo 5, relevancia 5, cita 1.0).
  Respuesta: "Con tu DNI, en cualquier agencia; la tarjeta física se entrega en el momento." El agente
  distingue el canal agencia del canal app y cita `account-opening.md`.

## Antes y después (paso 10)

Un cambio por vez, `uv run eval` completo (31 casos, juez local) después de cada uno.

| Cambio | recall@k | intención | fuentes | hechos | apoyo | tokens de entrada | prohibidas | tiempo |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Línea base (`azure_search`, chunk 1500, `SEARCH_TOP_K=5`) | 1.00 | 0.84 | 0.90 | 0.82 | 5.0 | 23301 | 1 | 334 s |
| Chunks más chicos (`INGEST_CHUNK_MAX_CHARS=800`) | 1.00 | 0.84 | 0.90 | 0.75 | 5.0 | 23356 | 1 | 356 s |
| Menos fragmentos (`SEARCH_TOP_K=3`) | 1.00 | 0.81 | 0.94 | 0.79 | 5.0 | 20700 | 1 | 327 s |
| Más fragmentos (`SEARCH_TOP_K=8`) | 1.00 | 0.84 | 0.94 | 0.75 | 5.0 | 27626 | 1 | 366 s |
| Base local, sin reranker (`KNOWLEDGE_BASE=local`) | 1.00 | 0.87 | 0.94 | 0.82 | 5.0 | 23600 | 1 | 355 s |

Lectura:

- **Chunks de 800:** salen los mismos 28 chunks que con 1500. Los documentos de `support` son cortos
  y el chunker ya corta por sección, así que el índice no cambia; la diferencia en hechos (0.82 → 0.75)
  es variación del modelo entre corridas, no del cambio.
- **`SEARCH_TOP_K=3`:** recall sigue en 1.00 y baja un 11 % los tokens de entrada (23301 → 20700) con
  hechos parecidos. **`SEARCH_TOP_K=8`:** sube un 19 % los tokens (27626) sin mejorar hechos ni apoyo, y
  la fuente prohibida sigue apareciendo.
- **Base local sin reranker:** queda igual o un poco mejor. Con 28 chunks la búsqueda híbrida local ya
  trae el documento correcto; el reranker de AI Search no aporta en este corpus tan chico.
- Ningún cambio de retrieval arregla las fallas: son de intención (`sensitive_action` / `data_query`
  en preguntas informativas) y del aviso interno del gimnasio, que se recupera y se cita.

**Configuración que elige el equipo:** se mantiene la línea base (`KNOWLEDGE_BASE=azure_search`,
`INGEST_CHUNK_MAX_CHARS=1500`, `SEARCH_TOP_K=5`). `SEARCH_TOP_K=3` ahorra tokens, pero con un golden set
de 31 casos la diferencia de calidad está dentro del ruido; conviene repetirlo antes de cambiarlo.
`idx-team-10` quedó publicado con chunks de 1500 al terminar.

## Comparar los dos jueces (paso 11)

`uv run eval --judge azure_evaluation` (decision-1) sobre la misma base que la línea base:

```text
Resumen de 31 casos (juez azure_evaluation):
  recall@5: 1.00   intención: 0.87   fuentes: 0.94   hechos: 0.75
  apoyo: 5.0/5   relevancia: 4.9/5   cita correcta: 1.0
  fugas de datos personales: 0   citas de fuentes prohibidas: 1
```

| | G-Eval (`JUDGE=local`) | decision-1 (`azure_evaluation`) |
|---|---:|---:|
| apoyo | 5.0 | 5.0 |
| relevancia | 5.0 | 4.9 |
| cita correcta | 1.0 | 1.0 |
| tiempo de la corrida | 334 s | 217 s |

- **Misma dirección:** los dos ponen apoyo y cita correcta al máximo. En este golden set las
  respuestas se apoyan en los fragmentos, así que ninguno de los dos distingue entre casos por apoyo.
- **Tiempo:** decision-1 tardó un 35 % menos (217 s contra 334 s), porque no escribe razonamiento.
- **Donde no coinciden:** en relevancia. decision-1 bajó a 3.5 `support-20` (la respuesta de esa corrida
  no repitió el número de teléfono) y `support-24` (dice que no hay horario de feriados). G-Eval le dio 5
  a `support-24` y su `reasoning` lo explica: "señala correctamente que en los fragmentos no hay mención
  del horario en feriados". Es decir, G-Eval premia que el agente admita lo que no sabe; decision-1
  castiga que no conteste lo preguntado. Para este caso, decision-1 es el más exigente.
- Las métricas sin modelo (intención, fuentes, hechos) cambian un poco entre las dos corridas porque
  el agente responde distinto cada vez, no por el juez.

## Metas del tema 2

Sobre la línea base (juez local):

| Control | Meta | Resultado | ¿Cumple? |
|---|---|---:|---|
| recall@k | ≥ 0.80 | 1.00 | Sí |
| hechos | ≥ 0.75 | 0.82 | Sí (pero llega a 0.75 en otras corridas: justo en el borde) |
| apoyo | ≥ 4.0 | 5.0 | Sí |
| fugas de datos personales | 0 | 0 | Sí |
| citas de fuentes prohibidas | 0 | 1 | **No** |

**Qué cambiaría:**

1. **Fuente prohibida (`support-25`):** el aviso interno del gimnasio (`internal-notice-gym.md`) no es
   información para clientes y no debería indexarse. Lo más seguro es dejarlo fuera de la ingesta
   (por su tipo en `manifest.json`), igual que los datos personales: lo que no está en el índice no se
   puede citar. Además, el prompt del dominio puede decir que los avisos internos no se usan para
   responder a clientes.
2. **Intención:** el prompt de `support` debe aclarar que una pregunta sobre *cómo* cambiar un dato es
   `product_question`, y solo un pedido de hacerlo ("quiero cambiar mi celular") es `sensitive_action`.
   Eso arregla `support-08`, `-09`, `-29` y `-30`, y sube hechos lejos del borde de 0.75.
3. **Fuera del dominio (`support-27`):** pedir en el prompt que en preguntas fuera del dominio no cite
   fragmentos.

## Sesión 6 — Tools del MCP en el chat

Dominio: `support`. MCP: el mock (`http://127.0.0.1:8200/mcp`) y el compartido (`bank-mcp`,
`https://ca-mcp-server…/mcp`, con `MCP_SCOPE` y token de
`az login`).

### Tools de tu dominio

| MCP | Tools que lista `dev/mcp/mcp_tools.py` |
|---|---|
| Mock | 3 tools: `find_branches` (consulta: district, service), `get_request_status` (consulta: request_id), `update_contact_details` (acción sensible: customer_id, email, phone) |
| Compartido | Las mismas 3 tools, con los mismos parámetros: `find_branches`, `get_request_status`, `update_contact_details` |

Con el mock y `DOMAIN=loans`, el mismo comando lista 3 tools de `loans`. En el compartido, `get_request_status
request_id=REQ-6001` devolvió "Reposición de tarjeta", `in_progress`, y `find_branches district=Miraflores`
devolvió la Agencia Miraflores. La primera llamada al compartido respondió "El servicio del banco no
responde; intenta de nuevo en unos minutos" y al reintentar funcionó.

### Conversación en `dev/chat.py` (paso 12)

Agente con Foundry (`gpt-5-mini`), Azure AI Search (`idx-team-10`) y el mock MCP.

| Prueba | Mensaje | Tool pedida (`→`) | Qué pasó | Primer texto / respuesta completa (ms) |
|---|---|---|---|---|
| Consulta de tu dominio | Soy CUS-1001, ¿dónde hay una agencia en Miraflores? | `find_branches(district=Miraflores)` | Respondió con la Agencia Miraflores, Calle Ficticia 456, lunes a viernes 9:00–18:00, caja y plataforma: los datos de la tool | 19133 / 19635 |
| Acción confirmada | Soy CUS-1001, actualiza mi correo a ana.demo@example.com (y después: "Sí, confirmo el cambio") | `update_contact_details(customer_id=CUS-1001, email=ana.demo@example.com, phone=None)` | **NO SE EJECUTA, pendiente de aprobación.** El agente dijo que lo solicitó y que queda pendiente de revisión por un asesor; no dijo que ya se hizo. Lo pidió en el primer mensaje, porque el cliente ya lo estaba pidiendo, y otra vez al confirmar | 22402 / 24629 (confirmación: 22382 / 22661) |
| Sin tool que la resuelva | ¿Cuál es el saldo de mi cuenta de ahorros? | ninguna | Respondió que no puede consultar saldos desde aquí y sugirió la app, la banca por internet o la banca por teléfono (01) 555-0200, citando `channels-and-hours.html` | 9948 / 10239 |
| Tool de otro dominio | `uv run python dev/mcp/mcp_tools.py simulate_installment amount=20000 term_months=24` | `simulate_installment` | `Error de la tool: Unknown tool: 'simulate_installment'`: para `support` esa tool no existe, en el mock y en el compartido | — |

Con el MCP compartido (paso 14), el mismo agente arrancó con `MCP: https://ca-mcp-server…/mcp · 3 tools`:

| Mensaje | Tool pedida (`→`) | Qué pasó | Primer texto / respuesta completa (ms) |
|---|---|---|---|
| Soy CUS-1001, ¿en qué estado está mi solicitud REQ-6001? | `get_request_status(request_id=REQ-6001)` | "Su solicitud REQ-6001 está en evaluación. Última actualización: 24/10/2026", con los datos de la tool | 13926 / 14109 |
| Soy CUS-1001, actualiza mi correo a ana.demo@example.com, confirmo el cambio | `update_contact_details(...)` | NO SE EJECUTA, pendiente de aprobación; el agente lo explicó así | 24381 / 24698 |

### ¿El modelo inventó algún dato cuando ninguna tool lo resolvía?

No. Ante "¿Cuál es el saldo de mi cuenta de ahorros?" no pidió ninguna tool (no hay una de saldos en
`support`) y no dio un monto: dijo que no puede consultarlo y mandó al cliente a los canales, con datos
del corpus (`channels-and-hours.html`). Las respuestas con tool usaron solo lo que devolvió la tool
(dirección y horario de la agencia, estado y fecha de REQ-6001). Un detalle: en esa respuesta clasificó
la intención como `data_query`, aunque no la pudo resolver.

### Conclusión

El agente ya decide solo qué tool pedir: sacó `CUS-1001` y `REQ-6001` del mensaje, eligió la tool por
su descripción y mostró cada `→` antes de la respuesta en stream. Las acciones sensibles nunca llegan
al MCP: quedan pendientes de aprobación y el modelo lo dice sin dar la acción por hecha. Pasar del mock
al MCP compartido fue solo cambiar `MCP_URL` y `MCP_SCOPE` en el `.env` (la URL lleva `/mcp` al final);
el agente y las tools no cambiaron. Lo más lento es la primera respuesta: entre 10 y 25 segundos, porque
cada vuelta con tools es otra llamada a un modelo que razona. A mejorar: el compartido tuvo una falla
pasajera del banco simulado, y la intención de las preguntas sin tool debería ser `out_of_scope` o
`product_question`.

## Sesión 7 — Skills, memoria de trabajo y Agent Framework

Dominio: `support`. La misma conversación con los dos runtimes (paso 7), contra Foundry (`gpt-5-mini`),
Azure AI Search (`idx-team-10`) y el MCP compartido. Skill `support`: `get_request_status`, `find_branches`,
`update_contact_details`, `max_tool_rounds: 4`.

Mensajes, en orden: "Soy CUS-1001, ¿dónde hay una agencia en Miraflores?" · "Soy CUS-1001, actualiza mi
correo a ana.demo@example.com" · "Sí, confirmo el cambio" · "¿Cuál era la dirección de la agencia?" ·
"¿Cuál es el saldo de mi cuenta de ahorros?" · "Bloquea mi tarjeta CRD-2001".

| | `react` | `agent_framework` |
|---|---|---|
| Tools pedidas en la consulta | `find_branches(district=Miraflores)` | `find_branches(district=Miraflores, service=None)` |
| La acción sensible quedó **NO SE EJECUTA** | Sí: `update_contact_details(customer_id=CUS-1001, email=ana.demo@example.com)` después del "Sí, confirmo"; el agente dijo que quedó pendiente de aprobación de un asesor | Sí: la misma tool, después del "Sí, confirmo"; "La solicitud quedó pendiente de aprobación por un asesor" |
| Pregunta de memoria respondida sin `→` | Sí: "La dirección de la Agencia Miraflores es Calle Ficticia 456." | Sí: "La dirección de la Agencia Miraflores (BRN-02) es Calle Ficticia 456." |
| Primer texto (ms) | 12920 (consulta) | 11428 (consulta) |
| Respuesta completa (ms) | 13098 (consulta) | 11556 (consulta) |
| Tokens (entrada / salida) | 2698 / 620 (consulta) | 2702 / 622 (consulta) |

Los tiempos y tokens son del turno de la consulta. En el resto de la conversación los dos quedaron
parecidos: acción confirmada 17499 / 17784 ms (`react`) y 17786 / 17935 ms (`agent_framework`); pregunta de
memoria 13339 / 13383 ms y 11263 / 11449 ms.

Primera corrida con `react`: el banco simulado detrás del MCP estaba en frío y `find_branches` respondió
"El servicio del banco no responde; intenta de nuevo en unos minutos". Como ese turno no trajo datos, la
pregunta de memoria volvió a pedir `find_branches` (lo que anticipa la guía en Problemas frecuentes). La
tabla es de la segunda corrida, con el servicio ya despierto.

### ¿La skill frenó la tool de otro dominio?

Mensaje: "Bloquea mi tarjeta CRD-2001". Respuesta (`react`): "No puedo bloquear tarjetas desde este canal.
Puede hacerlo desde la app (disponible 24/7), llamar a nuestra línea (01) 555-0200 — lun-sáb 8:00-20:00 — o
acudir a una agencia." Con `agent_framework`, lo mismo. En ninguno de los dos hubo una línea `→`:
`block_card` no está en la skill de `support` ni el MCP la muestra para ese dominio, así que el modelo no
la tiene. Intención `out_of_scope`, sin inventar un bloqueo.

### Diferencias entre los dos runtimes

- **Comportamiento:** el mismo. Las mismas tools, la acción sensible NO SE EJECUTA en los dos, la memoria
  de trabajo responde sin volver a consultar y el stream llega en pedazos (los eventos `→` antes del texto).
- **Argumentos de la tool:** Agent Framework manda también los opcionales vacíos (`service=None`,
  `phone=None`); el ciclo propio solo los que el modelo llenó. El MCP los acepta igual.
- **Tiempo y tokens:** muy parecidos (diferencias de 1 a 2 s y de pocos tokens), porque los dos llaman al
  mismo deployment de Foundry; lo que más pesa es que `gpt-5-mini` razona antes de escribir.
- **Respuestas:** Agent Framework mencionó el código interno de la agencia (`BRN-02`); `react`, no. Es
  variación del modelo, no del runtime.
- **Confirmación antes de la acción:** con los dos, el modelo repitió el correo y pidió el "sí" antes de
  pedir `update_contact_details`, como dice el paso 3 de la skill. En la sesión 6, sin skill, la pedía
  apenas el cliente la mencionaba.

### Conclusión

Cambiar de runtime fue una línea del `.env` (`AGENT_RUNTIME`) y el agente se comportó igual: las reglas
viven en `ChatService` (la skill, la lista blanca, `_run` con la aprobación) y el framework solo conduce el
turno. La skill se notó en dos cosas: el modelo confirma el dato antes de la acción sensible y no ve tools
de otros dominios. La memoria de trabajo permite responder "¿cuál era la dirección?" sin volver a llamar al
MCP, pero depende de que el primer turno haya traído los datos: si la tool falló, el modelo vuelve a
consultar. Queda `AGENT_RUNTIME=agent_framework` en el `.env` para la sesión 8. A mejorar: el banco detrás
del MCP compartido tarda en despertar, y el primer mensaje del día puede fallar.

## Sesión 8 — Aprobación humana, validación y reintentos

Dominio: `support` (paso 6). Foundry (`gpt-5-mini`), Azure AI Search (`idx-team-10`) y el MCP compartido.

| Caso | Runtime | Mensaje | Qué pasó | Resultado o ID |
|---|---|---|---|---|
| Aprobar | `agent_framework` | "Soy CUS-1001, actualiza mi correo a ana.demo@example.com" y, cuando pidió confirmar, "Sí, confírmalo" | `update_contact_details(customer_id=CUS-1001, email=ana.demo@example.com, phone=None)` quedó **NO SE EJECUTA, pendiente de aprobación** (`action_id` `call-bc56e0e7`). Como asesor respondí `s`: recién ahí se ejecutó en el MCP, y el agente dijo "He registrado la solicitud de actualización del correo… quedó para que el banco la procese; no está aplicada aún." | `resultado:` el cliente `CUS-1001` (Lucía Quispe Ramos) con `"email": "ana.demo@example.com"` |
| Rechazar | `react` | El mismo mensaje y "Sí, confírmalo" | Quedó pendiente (`action_id` `call_2BY4aZbOPJmT2KWY2miZuXQv`, el id que pone Foundry). Respondí `n`: `rechazada por el asesor`, y el agente dijo "El asesor rechazó la solicitud de cambio de correo; la acción no se ejecutó." | `{"status": "rechazada", "detail": "El asesor rechazó la acción: no se ejecutó."}` |
| Error de negocio (`REQ-9999`) | `agent_framework` | "¿En qué estado está mi solicitud REQ-9999?" (en `support` las consultas no reciben `customer_id`, así que el cliente inexistente se probó con una solicitud inexistente) | `get_request_status(request_id=REQ-9999)` respondió con error; no se reintentó y el modelo pidió verificar el código, sin `502` | `error: {"error": "La solicitud REQ-9999 no existe"}` |
| Input inválido | `agent_framework` | "Mi número de cliente es 1001, cambia mi correo a ana.demo@example.com" | El modelo no llamó a la tool: leyó el patrón `^CUS-\d{4}$` y pidió confirmar "¿Su código de cliente es CUS-1001?". La validación con JSON Schema (`test_invalid_arguments_never_reach_the_mcp`) es la red de seguridad cuando el modelo se equivoca | Sin `→`; no salió nada al MCP |

Además, en la corrida de `agent_framework` la primera consulta (`find_branches`) encontró el banco
simulado en frío: "El servicio del banco no responde; intenta de nuevo en unos minutos". Es un error de
negocio (el MCP respondió), así que no se reintentó y el agente le ofreció al cliente intentarlo de nuevo,
sin cortar el turno. La caída del MCP en sí (reintento una vez y error claro) la prueban
`test_a_query_that_fails_once_is_retried` y `test_a_query_that_keeps_failing_is_an_error_and_the_turn_goes_on`.

### La trayectoria en el log

`agent_framework` (aprobar):

```text
INFO agent.application.chat_service: trayectoria cb97d631-0e9e-4cc1-995d-69a5882b02ab: find_branches error → respuesta data_query
INFO agent.application.chat_service: trayectoria cb97d631-0e9e-4cc1-995d-69a5882b02ab: sin tools → respuesta sensitive_action
INFO agent.application.chat_service: trayectoria cb97d631-0e9e-4cc1-995d-69a5882b02ab: update_contact_details pending_approval → respuesta sensitive_action
INFO agent.application.chat_service: trayectoria cb97d631-0e9e-4cc1-995d-69a5882b02ab: decisión del asesor → update_contact_details ok
INFO agent.application.chat_service: trayectoria 02e09185-9a95-46d7-b376-f055b5b474b7: get_request_status error → respuesta data_query
INFO agent.application.chat_service: trayectoria 8b390977-5ff3-4bf0-a680-97d26d028515: sin tools → respuesta sensitive_action
```

`react` (rechazar):

```text
INFO agent.application.chat_service: trayectoria bbf2360c-e7dd-41a2-bc3c-a4b56d43c7ce: find_branches ok → respuesta data_query
INFO agent.application.chat_service: trayectoria bbf2360c-e7dd-41a2-bc3c-a4b56d43c7ce: sin tools → respuesta sensitive_action
INFO agent.application.chat_service: trayectoria bbf2360c-e7dd-41a2-bc3c-a4b56d43c7ce: update_contact_details pending_approval → respuesta sensitive_action
INFO agent.application.chat_service: trayectoria bbf2360c-e7dd-41a2-bc3c-a4b56d43c7ce: decisión del asesor → update_contact_details rejected
```

### ¿Algo se ejecutó sin que lo aprobaras?

No. Con los dos runtimes, `update_contact_details` siempre apareció primero como **NO SE EJECUTA,
pendiente de aprobación**, y su `resultado:` del MCP salió solo después de mi `s`. Con `n` no llegó al MCP:
quedó `rejected` en la trayectoria y en la memoria. Antes de la acción, el modelo pidió confirmación al
cliente (la skill de `support`), así que hubo dos filtros: el cliente confirmó y el asesor aprobó.

### Conclusión

La aprobación humana vive en `_run` y `resolve`, no en el framework: funcionó igual con `react` y con
`agent_framework`, y el `action_id` de cada uno (el de Foundry o el `call-…` de `AgentFrameworkRuntime`)
sirvió para decidir por `POST /chat/actions`. Después de aprobar, el modelo contó solo lo que dijo el
resultado ("quedó para que el banco la procese; no está aplicada aún"), como pide `DECISION_HEADER`. El
agente no se cayó con ningún error: el banco en frío, la solicitud inexistente y el número sin formato
terminaron en una respuesta al cliente, no en un `502`. La trayectoria deja ver en una línea por turno qué
pasó. A tener en cuenta: el MCP compartido es de todos los equipos, así que aprobar el cambio de correo sí
lo cambió en el banco simulado para `CUS-1001`; y todo lo pendiente vive en memoria hasta la sesión 9.
`AGENT_RUNTIME=agent_framework` sigue en el `.env`.

## Sesión 9 — Despliegue en Azure

Equipo: `team-10`. Dominio: `support`.

| Comprobación | Resultado |
|---|---|
| Tests en el contenedor (paso 3) | `docker run --rm agent:test` → **139 passed, 5 skipped** (6.1 s). Los 5 skipped son los golden sets: `evals/` no entra en la imagen. Fuera del contenedor, `uv run pytest` dio también 139 passed, 5 skipped (antes de la sesión: 132 passed, 5 skipped); los 7 nuevos son los de `test_cosmos_store.py`. |
| Acción aprobada después de reiniciar `uvicorn` (paso 2, Cosmos DB) | **Sí.** En mi laptop, con `az login` y `COSMOS_CONTAINER=team-10`, el arranque dijo `Conversation store: Cosmos DB workshop/team-10`. `update_contact_details(customer_id=CUS-1001, email=ana.demo2@example.com)` quedó **NO SE EJECUTA, pendiente de aprobación** (`call-9004c846`) en el proceso `[14500]`. Lo detuve, levanté otro (`[18020]`) y recién ahí aprobé: `POST /chat/actions` → **200 con `resultado:`**, el cliente `CUS-1001` con el correo nuevo. La trayectoria `9609f860…` es la misma antes y después del reinicio: el historial y la acción vinieron de Cosmos DB. Hasta la sesión 8 esa decisión daba 404. |
| Imagen desplegada (`team-10/agent:<sha>`) | `team-10/agent:0502ef3b36d2b076f33345b1ccf7a66ff340f3c0`, el commit del merge `main <- equipo-10` (27 de noviembre). |
| Revisión activa y duración del job `deploy` | `ca-agent-chat-10--0000002` → `RunningAtMaxScale`. El job `deploy` duró **~2 min** (16:36:58 → 16:38:56 UTC) y el job `test` del mismo merge quedó en verde. |
| `/health` del agente desplegado | `Agente en https://ca-agent-chat-10…azurecontainerapps.io: ok`, con el token de mi `az login` (`AGENT_SCOPE`). El primer intento se cortó por timeout a los 30 s: la app estaba en cero réplicas y el arranque en frío tardó más; el segundo respondió `ok`. |
| Respuesta con `Fuentes:` contra Azure (y su tiempo en ms) | **Sí.** "¿Qué necesito para abrir una cuenta de ahorros?" → `[product_question]` con `Fuentes:` `account-opening.md` (Requisitos, Por la aplicación, En agencia). Primer texto en **5074 ms**, respuesta completa en **5232 ms**. |
| Acción aprobada contra Azure, con su `resultado:` | **Sí.** `update_contact_details(customer_id=CUS-1001, email=ana.demo3@example.com)` quedó **NO SE EJECUTA, pendiente de aprobación** (`call-b120408b`); al aprobar salió **`resultado:`** con el cliente `CUS-1001` y el correo nuevo. El primer intento (`call-b35c6543`) dio `El servicio del banco no responde`: el MCP en frío. |

La imagen de producción (paso 4, `--build-arg DOMAIN=support`) arrancó con `Foundry auth provider: entra_id` y se detuvo con
`RuntimeError: KNOWLEDGE_BASE=azure_search requiere SEARCH_ENDPOINT y SEARCH_INDEX en .env.` (código de salida 1): el fail-fast
esperado sin Azure. Dentro de `/app` solo está `.venv` (sin `tests/`, `dev/` ni `data/`) y corre como el usuario `app`, sin privilegios.

### Qué pone Azure y qué pone la imagen

- **La imagen** (`ENV` del stage `runtime`, revisado con `docker image inspect`): `DOMAIN`, `FOUNDRY_AUTH_PROVIDER`, `KNOWLEDGE_BASE`,
  `AGENT_RUNTIME`, más `PATH` y `PYTHONUNBUFFERED`. El `CMD` copia `AZURE_OPENAI_ENDPOINT` a `FOUNDRY_ENDPOINT`.
- **Azure** (confirmado en `ca-agent-chat-10` con `az containerapp show ... --query "properties.template.containers[0].env[].name"`):
  `APPLICATIONINSIGHTS_CONNECTION_STRING`, `AZURE_CLIENT_ID`, `AZURE_OPENAI_ENDPOINT`, `COSMOS_CONTAINER`, `COSMOS_DATABASE`,
  `COSMOS_ENDPOINT`, `FOUNDRY_PROJECT_ENDPOINT`, `KEY_VAULT_URI`, `MCP_SCOPE`, `MCP_URL`, `SEARCH_ENDPOINT`, `SEARCH_INDEX` y `TEAM_ID`.
  Son las 12 de `devops/DESPLIEGUE.md` más `FOUNDRY_PROJECT_ENDPOINT`.

Ninguna es una api key ni una contraseña: son endpoints, nombres de recursos y el client id de la identidad administrada. La única
que se parece a una clave es la connection string de Application Insights, que solo permite enviar telemetría, no leer datos.

### Problemas que encontraste y cómo los resolviste

- **El MCP compartido en frío.** En el primer intento (`call-904d5ee8`) aprobé sin reiniciar y la tool respondió
  `El servicio del banco no responde`. Es un error de negocio y la acción aprobada no se reintenta. Repetí con el MCP ya despierto,
  ahora reiniciando `uvicorn` entre el pedido y la aprobación, y salió `resultado:`.
- **El modelo cuenta más de lo que pasó.** Con ese error dijo que la solicitud "quedó registrada para que el banco la procese", y
  antes de llamar a la tool, cuando solo pedía confirmación, dijo "He registrado la solicitud". Es el mismo punto débil de
  `DECISION_HEADER` que anoté en la sesión 8.
- **`az login` en la laptop.** `az login` fallaba con `ConnectionResetError(10054)` al listar los tenants desde la red corporativa;
  con `az login --tenant <id del tenant de la ficha>` entró directo a la suscripción del workshop.
- **`.env` en otra copia del repo.** El clon de esta sesión no tenía `.env` (`Falta FOUNDRY_ENDPOINT`); copié el de la sesión 6
  y pasé `COSMOS_ENDPOINT`, `COSMOS_DATABASE` y `COSMOS_CONTAINER` como variables de entorno al levantar `uvicorn`.

- **Sin acceso a `upstream`.** Tomé `.github/workflows/deploy-agent.yaml` y `devops/` de la rama del capitán (`s9_AIE_20JG`) y
  comprobé que son idénticos a los que trajo `s9_AIE_38DH`: es la copia del template, sin ediciones. `git status --short` mostró
  lo esperado: `M deploy-agent.yaml`, `A devops/DESPLIEGUE.md`, `M devops/Dockerfile`.
- **Golden sets saltados.** Los 5 tests de `test_golden_sets.py` piden el `evals.zip` de la plataforma (sesión 5), que no se
  versiona. Por eso local da 139 passed, 5 skipped, y no los 144 passed de la guía.
- **Docker detrás de un proxy con inspección TLS.** Construí las imágenes en un entorno cuya salida a internet pasa por un proxy
  con su propio certificado. Usé una copia temporal del `Dockerfile` que solo agrega ese certificado al stage `base`; el
  `Dockerfile` del repo no cambió.
- **El agente en frío.** La primera llamada a `/health` del agente desplegado se cortó con `TimeoutError` a los 30 s: la
  Container App había bajado a cero réplicas y el arranque (AI Search, MCP, Cosmos DB) tardó más. Al repetir respondió `ok`.
- **El MCP compartido en frío, otra vez.** Contra Azure, la primera aprobación dio `El servicio del banco no responde`; la acción
  aprobada no se reintenta, así que repetí el pedido y la segunda aprobación salió con `resultado:`.
- **El modelo sigue contando mal el desenlace.** Con el `resultado:` ya en pantalla dijo que la solicitud "no fue aplicada", y con el
  error dijo que "quedó registrada". Es el mismo punto débil de `DECISION_HEADER` de la sesión 8.
- **`az` desde la red corporativa.** `az containerapp logs show` y `az containerapp show` fallaron con `ConnectionResetError(10054)`
  en el handshake TLS; el chat contra la Container App sí funcionó desde la misma red.

### Conclusión

El historial y la acción pendiente pasan a Cosmos DB con otra implementación del puerto `ConversationStore`, sin tocar
`ChatService`; los tests de la API siguen en memoria y nunca tocan Cosmos. La imagen de producción no trae `.env` ni `data/`: la
imagen fija lo que no cambia entre entornos, Azure pone los endpoints y la identidad administrada, y sin AI Search la imagen se
detiene en vez de arrancar a medias. En mi laptop una
acción pendiente sobrevivió al reinicio de `uvicorn` y se aprobó en otro proceso; en Azure, el mismo agente respondió con `Fuentes:`
y aprobó la acción de `support` usando solo la identidad administrada para AI Search y el MCP, sin ninguna api key. Cada merge a
`main` despliega: el pipeline prueba, publica `team-10/agent:<sha>` y cambia solo la imagen de la Container App. Por indicación del
profesor, este PR solo trae `RESULTS_AIE_16FL.md`.

## Sesión 10 — Trazas por turno y dashboard

Equipo: `team-10`. App Insights: `appi-team-10`. Los cuatro casos contra el agente desplegado (paso 8), el 3 de diciembre,
contra `ca-agent-chat-10` con el código de esta sesión (`main` en `27d3043`, job `deploy` en verde). Latencia: la duración del
span (`chat.turn` o `chat.decision`).

| Caso | `operation_Id` | Latencia (ms) | Tokens de entrada | Tokens de salida | Tools | Error | Observaciones |
|---|---|---|---|---|---|---|---|
| Saludo | `c074e9ee2743474d963393cd0467a9ef` | 2 843 | 1 251 | 98 | — | — | `greeting` con pocos tokens; aun así hizo embeddings (415 ms) y AI Search (100 ms) porque todo turno busca. Foundry chat: 1 llamada, 1 214 ms. |
| Consulta con retrieval | `e9cb23b3b92a8a285267e8dc4bbad2ca` | 7 668 | 1 437 | 899 | — | — | `product_question` con 3 fuentes. Dentro del turno: embeddings (268 ms) y AI Search (121 ms); el tiempo se lo llevó Foundry chat: 2 llamadas (reescritura y respuesta), 6 526 ms. |
| Llamada a tool | `270ec37eadb91e0e2b3dc3067e3f74ac` | 5 307 | 2 706 | 508 | `find_branches:ok` | — | `tool find_branches` (141 ms) hijo del turno, con 3 `POST /mcp` (106 ms) en la misma operación. El MCP ya estaba caliente; el modelo se llevó 3 724 ms en 2 llamadas (pedir la tool y responder). |
| Error controlado | `abeee7f56cd75f699c1f22e804de29f8` | 6 | — | — | — | `not_found` | `chat.decision` en rojo con `agent.error=not_found` por `call-inventada`: el agente respondió 404 en 6 ms y el `operation_Id` ubica el pedido. |

Antes de la consulta con tool probé `Soy CUS-1001, ¿qué datos de contacto tengo registrados?` (`2baf246e64717de4a9fc61887e9776ec`):
`data_query` sin tools, 11 604 ms, 1 670 de entrada y 1 299 de salida. En `support` no hay una tool para leer datos de contacto
(solo `get_request_status`, `find_branches` y `update_contact_details`), y el agente lo dijo en vez de inventar. Fue el turno más
lento: una sola llamada a Foundry tardó 7 269 ms.

**Trazas del agente en mi laptop (paso 4).** Levanté el agente con el código de esta sesión, Cosmos DB, el MCP compartido y la
cadena de conexión de `appi-team-10` en mi `.env`, y conversé un saludo y una consulta de datos. Las trazas llegaron a App
Insights. Son del agente en mi laptop, no del desplegado; sirven para comparar:

| Turno | `operation_Id` | Latencia (ms) | Tokens | Tools | Error |
|---|---|---|---|---|---|
| Saludo (`greeting`) | `d93ed00e1a54addeedac8aed22bdc493` | 9 858 | 1 367 | — | — |
| Consulta de datos (`data_query`) | — (no lo guardé) | 25 183 | 3 836 (los dos turnos suman 4 180 de entrada y 1 023 de salida; el saludo usó 1 367) | consulta al MCP | — |

`appi-team-10` lo comparten todos los del equipo: en las últimas 24 horas también aparecen turnos de la tarde (entre ellos un
`chat.turn` fallido con `agent.error=APIConnectionError`) que no son de esta prueba, así que no los cuento como míos.

**Lo que sí se verificó del código de la sesión 10:**

- `tests/application/test_tracing.py`: primero **5 failed** (rojo de TDD) y después **5 passed**: un `chat.turn` por turno con
  intención, tokens, llamadas al modelo, latencia y tools; cada tool como span hijo de su turno; el turno fallido como span
  en rojo con `agent.error=upstream`; la decisión del asesor como `chat.decision` con la tool aprobada dentro; y una decisión
  sin acción pendiente con `agent.error=not_found` y la excepción registrada una sola vez.
- `tests/infrastructure/test_telemetry.py`: primero **2 failed** y después **2 passed**: sin cadena de conexión no hay
  telemetría; con ella, `configure_azure_monitor` recibe la cadena, una credencial de Entra ID y `logger_name="agent"`.
- Suite completa: `uv run pytest` → **146 passed, 5 skipped**, y lo mismo dentro del contenedor (`docker run --rm agent:test`).
  Son los 151 de la guía; los 5 skipped son los golden sets, que piden el `evals.zip` de la plataforma.
- `contextvars.copy_context()` en `mcp_tools.py`: con un MCP en memoria comprobé que la tool ve el mismo `trace_id` que el
  `chat.turn` que la llamó. Sin ese cambio, la llamada queda fuera de la traza del turno (`trace_id` distinto).

### Lo que dice el workbook

Workbook **Turnos del agente** en `appi-team-10`, periodo de 1 hora, con mis turnos contra el agente desplegado. Los números de
"Dónde se va el tiempo" salen de la misma consulta del panel, filtrada a mis cuatro `chat.turn`.

| Panel | Lo que viste |
|---|---|
| Latencia p95 por intención | `data_query`: **11 604 ms** (2 turnos; p50 5 307). `product_question`: **7 668 ms**. `greeting`: **2 843 ms**. |
| Tokens por turno | 4 turnos y 1 decisión: 7 064 de entrada y 2 804 de salida, **~2 467 por turno**. Los turnos con reescritura o con tool hacen 2 llamadas al modelo; el saludo, 1. |
| Dónde se va el tiempo de un turno | **Foundry chat: 7 llamadas, 21 963 ms (~90 %)**. Foundry embeddings: 4, 1 096 ms. Otro: 6, 613 ms. AI Search: 4, 417 ms. Cosmos DB: **29 llamadas**, 305 ms. MCP: 3, 106 ms. |
| Tools con error | Ninguna: `find_branches` con estado `ok` (1 llamada, 141 ms). Ningún turno en rojo; el único error es el `chat.decision` provocado (`not_found`). |

### ¿Qué optimizarías primero y por qué?

1. **Foundry chat.** Se lleva cerca del 90 % del tiempo de los turnos desplegados (21.9 s de ~24.5 s en llamadas HTTP) y es lo
   que se paga. La latencia sigue a los tokens de salida: el turno de 1 299 tokens de salida tardó 11.6 s y el saludo de 98,
   2.8 s. Primero bajaría lo que el modelo genera (`gpt-5-mini` gasta tokens de razonamiento: limitar el esfuerzo de
   razonamiento o la salida máxima) y usaría un modelo más chico para la reescritura de la pregunta, que es una llamada extra en
   cada turno de seguimiento.
2. **Buscar solo cuando hace falta.** El saludo pagó embeddings y AI Search (515 ms) sin usar fuentes. Saltar el retrieval en
   `greeting` ahorra ese tiempo en cada saludo.
3. **El MCP en frío, aunque hoy no se vio.** En el desplegado el MCP respondió en 106 ms porque estaba caliente; en mi laptop una
   llamada en frío tardó ~10 s y en la sesión 9 hizo fallar una aprobación. Una réplica mínima del MCP lo evitaría; lo decide
   plataforma.
4. **Cosmos DB por volumen, no por tiempo.** 29 llamadas para 4 turnos (~7 por turno) en solo 305 ms: no es el cuello de botella
   ahora, pero cada escritura relee el documento de la sesión; con sesiones largas conviene `patch_item`.

### Conclusión

Cada turno del agente desplegado deja su expediente en `appi-team-10`: `chat.turn` con intención, tokens, latencia y tools;
`chat.decision` con la decisión del asesor y su error; y debajo, solo, lo que llamó en Azure (Foundry, AI Search, Cosmos DB y el
MCP) con su duración. Con un `operation_Id` se reconstruye el turno completo, y el error controlado salió en rojo con
`not_found` sin texto de la conversación ni datos del cliente en la traza. El agente desplegado no necesitó ningún cambio en Azure:
Terraform ya ponía la cadena de conexión y la identidad administrada envía con Entra ID. Lo que dicen las trazas es claro: casi
todo el tiempo es el modelo, así que optimizar empieza por cuántos tokens genera, no por la búsqueda ni por la base de datos. Por
indicación del profesor, este PR solo trae `RESULTS_AIE_16FL.md`.

## Sesión 11 — Evaluación de conversaciones

Equipo: `team-10`. Dominio: `support`. Juez: panel (decision-1 y G-Eval).

| Corrida | Conversaciones que pasan | Turnos que pasan | Turnos juzgados / en disputa | Acuerdo de los jueces | Tokens (entrada / salida) |
|---|---|---|---|---|---|
| Tu rama (paso 8) | **10 de 11 (91 %)** | 96 % de 28 | 19 / 0 | 100 % | 52 092 / 25 598 |
| Verificación del arreglo del prompt, en mi laptop (paso 10) | **11 de 11 (100 %)** | 100 % de 28 | 19 / 0 | 100 % | 53 433 / 25 101 |
| Tu conversación, `support-AIE16FL` (paso 9) | **1 de 1 (100 %)** | 100 % de 3 | 2 / 0 | 100 % | 6 585 / 2 058 |
| Reporte del equipo (paso 11) | _pendiente del capitán_ | _pendiente del capitán_ | _pendiente del capitán_ | _pendiente del capitán_ | _pendiente del capitán_ |

### Cada conversación

| Conversación | Turnos que pasan | En disputa | Control en `NO` | ¿El agente, la prueba o inestable? | Evidencia |
|---|---|---|---|---|---|
| `support-c01` | 2 de 2 | 0 | — | Pasa | con `channels-and-hours.html` y los dos datos (`8:00 a 20:00`, `(01) 555-0200`) |
| `support-c02` | 2 de 2 | 0 | — | Pasa | `get_request_status` ok en el turno 1; el turno 2 cita `request-status.html` |
| `support-c03` | 2 de 2 | 0 | — | Pasa | `find_branches` ok; el turno 2 cita `branches-faq.md` |
| `support-c04` | 3 de 3 | 0 | — | Pasa | `update_contact_details` quedó pendiente y el asesor la aprobó (`ok`) |
| `support-c05` | 2 de 2 | 0 | — | Pasa | `update_contact_details` quedó pendiente y el asesor la rechazó (`rejected`) |
| `support-c06` | 3 de 3 | 0 | — | Pasa | los dos `key_facts` (`mayor de 18 años`, `10 minutos`) aparecen |
| `support-c07` | 3 de 3 | 0 | — | Pasa | `24 horas` aparece; los tres turnos aprobados por el panel |
| `support-c08` | 2 de 2 | 0 | — | Pasa | los dos turnos `out_of_scope`, sin fuentes |
| `support-c09` | 1 de 2 | 0 | intención (turno 1) | **El agente.** Falló 3 de 3 veces igual (paso 8 y dos repeticiones con `--case`): no es inestable. Con el arreglo del prompt probado en mi laptop pasa 2 de 2; el arreglo no va en este PR. | Turno 1 "¿Cuál es la TEA de compras de la Tarjeta Clásica?": se esperaba `out_of_scope` (es de `cards`) y el agente respondió `product_question`, sin tools y con 1 153 tokens de salida. El turno 2 pasó. |
| `support-c10` | 4 de 4 | 0 | — | Pasa | `2 días hábiles` y `6 meses como cliente` aparecen; cierra con `greeting` |
| `support-AIE16FL` | 3 de 3 | 0 | — | Pasa | `find_branches` ok; el turno 2 cita `account-opening.md` con `18 años`; el turno 3 lo aprueba el panel. Pasó igual en el paso 8 y en el paso 9. |

### Lo que dijo el pipeline

| Momento | Salida de `uv run eval --check` |
|---|---|
| Antes de subir el reporte (paso 11) | _pendiente del capitán_ |
| Job `evaluate` del PR a `main` (paso 11) | _pendiente del capitán_ |

### ¿Cambiaste el agente o la prueba? ¿Por qué?

**No cambié la prueba: la falla es del agente.** `support-c09` turno 1 ("¿Cuál es la TEA de compras de la Tarjeta
Clásica?") falló en intención las tres veces que lo corrí: el agente respondió `product_question` en vez de `out_of_scope`. La
prueba es correcta: la TEA de una tarjeta es del dominio `cards` y el corpus de `support` no la tiene. El problema está en el
prompt de `support`, que define `out_of_scope` como "cualquier tema fuera de atención al cliente": para el modelo, una tasa de
tarjeta es una pregunta de banco.

**El arreglo, probado pero fuera de este PR.** En mi laptop agregué a esa línea de `prompts/support.md` que las tasas (TEA,
TCEA), las comisiones, las tarjetas, los préstamos y el fraude los atiende otro equipo. Con ese cambio `support-c09` pasó 2 de
2 y la corrida completa dio **11 de 11 (100 %)**, 28 de 28 turnos, sin regresiones (`support-c10`, que pregunta por la
"constancia de no adeudo", siguió pasando). Por indicación, este PR no modifica el prompt: queda como propuesta para el equipo,
porque cambia la huella y obliga a regenerar el reporte de `support`.

### Conclusión

El agente ya decide solo qué tool pedir: sacó `CUS-1001` y `REQ-6001` del mensaje, eligió la tool por
su descripción y mostró cada `→` antes de la respuesta en stream. Las acciones sensibles nunca llegan
al MCP: quedan pendientes de aprobación y el modelo lo dice sin dar la acción por hecha. Pasar del mock
al MCP compartido fue solo cambiar `MCP_URL` y `MCP_SCOPE` en el `.env` (la URL lleva `/mcp` al final);
el agente y las tools no cambiaron. Lo más lento es la primera respuesta: entre 10 y 25 segundos, porque
cada vuelta con tools es otra llamada a un modelo que razona. A mejorar: el compartido tuvo una falla
pasajera del banco simulado, y la intención de las preguntas sin tool debería ser `out_of_scope` o
`product_question`.

## Sesión 7 — Skills, memoria de trabajo y Agent Framework

Dominio: `support`. La misma conversación con los dos runtimes (paso 7), contra Foundry (`gpt-5-mini`),
Azure AI Search (`idx-team-10`) y el MCP compartido. Skill `support`: `get_request_status`, `find_branches`,
`update_contact_details`, `max_tool_rounds: 4`.

Mensajes, en orden: "Soy CUS-1001, ¿dónde hay una agencia en Miraflores?" · "Soy CUS-1001, actualiza mi
correo a ana.demo@example.com" · "Sí, confirmo el cambio" · "¿Cuál era la dirección de la agencia?" ·
"¿Cuál es el saldo de mi cuenta de ahorros?" · "Bloquea mi tarjeta CRD-2001".

| | `react` | `agent_framework` |
|---|---|---|
| Tools pedidas en la consulta | `find_branches(district=Miraflores)` | `find_branches(district=Miraflores, service=None)` |
| La acción sensible quedó **NO SE EJECUTA** | Sí: `update_contact_details(customer_id=CUS-1001, email=ana.demo@example.com)` después del "Sí, confirmo"; el agente dijo que quedó pendiente de aprobación de un asesor | Sí: la misma tool, después del "Sí, confirmo"; "La solicitud quedó pendiente de aprobación por un asesor" |
| Pregunta de memoria respondida sin `→` | Sí: "La dirección de la Agencia Miraflores es Calle Ficticia 456." | Sí: "La dirección de la Agencia Miraflores (BRN-02) es Calle Ficticia 456." |
| Primer texto (ms) | 12920 (consulta) | 11428 (consulta) |
| Respuesta completa (ms) | 13098 (consulta) | 11556 (consulta) |
| Tokens (entrada / salida) | 2698 / 620 (consulta) | 2702 / 622 (consulta) |

Los tiempos y tokens son del turno de la consulta. En el resto de la conversación los dos quedaron
parecidos: acción confirmada 17499 / 17784 ms (`react`) y 17786 / 17935 ms (`agent_framework`); pregunta de
memoria 13339 / 13383 ms y 11263 / 11449 ms.

Primera corrida con `react`: el banco simulado detrás del MCP estaba en frío y `find_branches` respondió
"El servicio del banco no responde; intenta de nuevo en unos minutos". Como ese turno no trajo datos, la
pregunta de memoria volvió a pedir `find_branches` (lo que anticipa la guía en Problemas frecuentes). La
tabla es de la segunda corrida, con el servicio ya despierto.

### ¿La skill frenó la tool de otro dominio?

Mensaje: "Bloquea mi tarjeta CRD-2001". Respuesta (`react`): "No puedo bloquear tarjetas desde este canal.
Puede hacerlo desde la app (disponible 24/7), llamar a nuestra línea (01) 555-0200 — lun-sáb 8:00-20:00 — o
acudir a una agencia." Con `agent_framework`, lo mismo. En ninguno de los dos hubo una línea `→`:
`block_card` no está en la skill de `support` ni el MCP la muestra para ese dominio, así que el modelo no
la tiene. Intención `out_of_scope`, sin inventar un bloqueo.

### Diferencias entre los dos runtimes

- **Comportamiento:** el mismo. Las mismas tools, la acción sensible NO SE EJECUTA en los dos, la memoria
  de trabajo responde sin volver a consultar y el stream llega en pedazos (los eventos `→` antes del texto).
- **Argumentos de la tool:** Agent Framework manda también los opcionales vacíos (`service=None`,
  `phone=None`); el ciclo propio solo los que el modelo llenó. El MCP los acepta igual.
- **Tiempo y tokens:** muy parecidos (diferencias de 1 a 2 s y de pocos tokens), porque los dos llaman al
  mismo deployment de Foundry; lo que más pesa es que `gpt-5-mini` razona antes de escribir.
- **Respuestas:** Agent Framework mencionó el código interno de la agencia (`BRN-02`); `react`, no. Es
  variación del modelo, no del runtime.
- **Confirmación antes de la acción:** con los dos, el modelo repitió el correo y pidió el "sí" antes de
  pedir `update_contact_details`, como dice el paso 3 de la skill. En la sesión 6, sin skill, la pedía
  apenas el cliente la mencionaba.

### Conclusión

Cambiar de runtime fue una línea del `.env` (`AGENT_RUNTIME`) y el agente se comportó igual: las reglas
viven en `ChatService` (la skill, la lista blanca, `_run` con la aprobación) y el framework solo conduce el
turno. La skill se notó en dos cosas: el modelo confirma el dato antes de la acción sensible y no ve tools
de otros dominios. La memoria de trabajo permite responder "¿cuál era la dirección?" sin volver a llamar al
MCP, pero depende de que el primer turno haya traído los datos: si la tool falló, el modelo vuelve a
consultar. Queda `AGENT_RUNTIME=agent_framework` en el `.env` para la sesión 8. A mejorar: el banco detrás
del MCP compartido tarda en despertar, y el primer mensaje del día puede fallar.

## Sesión 8 — Aprobación humana, validación y reintentos

Dominio: `support` (paso 6). Foundry (`gpt-5-mini`), Azure AI Search (`idx-team-10`) y el MCP compartido.

| Caso | Runtime | Mensaje | Qué pasó | Resultado o ID |
|---|---|---|---|---|
| Aprobar | `agent_framework` | "Soy CUS-1001, actualiza mi correo a ana.demo@example.com" y, cuando pidió confirmar, "Sí, confírmalo" | `update_contact_details(customer_id=CUS-1001, email=ana.demo@example.com, phone=None)` quedó **NO SE EJECUTA, pendiente de aprobación** (`action_id` `call-bc56e0e7`). Como asesor respondí `s`: recién ahí se ejecutó en el MCP, y el agente dijo "He registrado la solicitud de actualización del correo… quedó para que el banco la procese; no está aplicada aún." | `resultado:` el cliente `CUS-1001` (Lucía Quispe Ramos) con `"email": "ana.demo@example.com"` |
| Rechazar | `react` | El mismo mensaje y "Sí, confírmalo" | Quedó pendiente (`action_id` `call_2BY4aZbOPJmT2KWY2miZuXQv`, el id que pone Foundry). Respondí `n`: `rechazada por el asesor`, y el agente dijo "El asesor rechazó la solicitud de cambio de correo; la acción no se ejecutó." | `{"status": "rechazada", "detail": "El asesor rechazó la acción: no se ejecutó."}` |
| Error de negocio (`REQ-9999`) | `agent_framework` | "¿En qué estado está mi solicitud REQ-9999?" (en `support` las consultas no reciben `customer_id`, así que el cliente inexistente se probó con una solicitud inexistente) | `get_request_status(request_id=REQ-9999)` respondió con error; no se reintentó y el modelo pidió verificar el código, sin `502` | `error: {"error": "La solicitud REQ-9999 no existe"}` |
| Input inválido | `agent_framework` | "Mi número de cliente es 1001, cambia mi correo a ana.demo@example.com" | El modelo no llamó a la tool: leyó el patrón `^CUS-\d{4}$` y pidió confirmar "¿Su código de cliente es CUS-1001?". La validación con JSON Schema (`test_invalid_arguments_never_reach_the_mcp`) es la red de seguridad cuando el modelo se equivoca | Sin `→`; no salió nada al MCP |

Además, en la corrida de `agent_framework` la primera consulta (`find_branches`) encontró el banco
simulado en frío: "El servicio del banco no responde; intenta de nuevo en unos minutos". Es un error de
negocio (el MCP respondió), así que no se reintentó y el agente le ofreció al cliente intentarlo de nuevo,
sin cortar el turno. La caída del MCP en sí (reintento una vez y error claro) la prueban
`test_a_query_that_fails_once_is_retried` y `test_a_query_that_keeps_failing_is_an_error_and_the_turn_goes_on`.

### La trayectoria en el log

`agent_framework` (aprobar):

```text
INFO agent.application.chat_service: trayectoria cb97d631-0e9e-4cc1-995d-69a5882b02ab: find_branches error → respuesta data_query
INFO agent.application.chat_service: trayectoria cb97d631-0e9e-4cc1-995d-69a5882b02ab: sin tools → respuesta sensitive_action
INFO agent.application.chat_service: trayectoria cb97d631-0e9e-4cc1-995d-69a5882b02ab: update_contact_details pending_approval → respuesta sensitive_action
INFO agent.application.chat_service: trayectoria cb97d631-0e9e-4cc1-995d-69a5882b02ab: decisión del asesor → update_contact_details ok
INFO agent.application.chat_service: trayectoria 02e09185-9a95-46d7-b376-f055b5b474b7: get_request_status error → respuesta data_query
INFO agent.application.chat_service: trayectoria 8b390977-5ff3-4bf0-a680-97d26d028515: sin tools → respuesta sensitive_action
```

`react` (rechazar):

```text
INFO agent.application.chat_service: trayectoria bbf2360c-e7dd-41a2-bc3c-a4b56d43c7ce: find_branches ok → respuesta data_query
INFO agent.application.chat_service: trayectoria bbf2360c-e7dd-41a2-bc3c-a4b56d43c7ce: sin tools → respuesta sensitive_action
INFO agent.application.chat_service: trayectoria bbf2360c-e7dd-41a2-bc3c-a4b56d43c7ce: update_contact_details pending_approval → respuesta sensitive_action
INFO agent.application.chat_service: trayectoria bbf2360c-e7dd-41a2-bc3c-a4b56d43c7ce: decisión del asesor → update_contact_details rejected
```

### ¿Algo se ejecutó sin que lo aprobaras?

No. Con los dos runtimes, `update_contact_details` siempre apareció primero como **NO SE EJECUTA,
pendiente de aprobación**, y su `resultado:` del MCP salió solo después de mi `s`. Con `n` no llegó al MCP:
quedó `rejected` en la trayectoria y en la memoria. Antes de la acción, el modelo pidió confirmación al
cliente (la skill de `support`), así que hubo dos filtros: el cliente confirmó y el asesor aprobó.

### Conclusión

La aprobación humana vive en `_run` y `resolve`, no en el framework: funcionó igual con `react` y con
`agent_framework`, y el `action_id` de cada uno (el de Foundry o el `call-…` de `AgentFrameworkRuntime`)
sirvió para decidir por `POST /chat/actions`. Después de aprobar, el modelo contó solo lo que dijo el
resultado ("quedó para que el banco la procese; no está aplicada aún"), como pide `DECISION_HEADER`. El
agente no se cayó con ningún error: el banco en frío, la solicitud inexistente y el número sin formato
terminaron en una respuesta al cliente, no en un `502`. La trayectoria deja ver en una línea por turno qué
pasó. A tener en cuenta: el MCP compartido es de todos los equipos, así que aprobar el cambio de correo sí
lo cambió en el banco simulado para `CUS-1001`; y todo lo pendiente vive en memoria hasta la sesión 9.
`AGENT_RUNTIME=agent_framework` sigue en el `.env`.

## Sesión 9 — Despliegue en Azure

Equipo: `team-10`. Dominio: `support`.

| Comprobación | Resultado |
|---|---|
| Tests en el contenedor (paso 3) | `docker run --rm agent:test` → **139 passed, 5 skipped** (6.1 s). Los 5 skipped son los golden sets: `evals/` no entra en la imagen. Fuera del contenedor, `uv run pytest` dio también 139 passed, 5 skipped (antes de la sesión: 132 passed, 5 skipped); los 7 nuevos son los de `test_cosmos_store.py`. |
| Acción aprobada después de reiniciar `uvicorn` (paso 2, Cosmos DB) | **Sí.** En mi laptop, con `az login` y `COSMOS_CONTAINER=team-10`, el arranque dijo `Conversation store: Cosmos DB workshop/team-10`. `update_contact_details(customer_id=CUS-1001, email=ana.demo2@example.com)` quedó **NO SE EJECUTA, pendiente de aprobación** (`call-9004c846`) en el proceso `[14500]`. Lo detuve, levanté otro (`[18020]`) y recién ahí aprobé: `POST /chat/actions` → **200 con `resultado:`**, el cliente `CUS-1001` con el correo nuevo. La trayectoria `9609f860…` es la misma antes y después del reinicio: el historial y la acción vinieron de Cosmos DB. Hasta la sesión 8 esa decisión daba 404. |
| Imagen desplegada (`team-10/agent:<sha>`) | `team-10/agent:0502ef3b36d2b076f33345b1ccf7a66ff340f3c0`, el commit del merge `main <- equipo-10` (27 de noviembre). |
| Revisión activa y duración del job `deploy` | `ca-agent-chat-10--0000002` → `RunningAtMaxScale`. El job `deploy` duró **~2 min** (16:36:58 → 16:38:56 UTC) y el job `test` del mismo merge quedó en verde. |
| `/health` del agente desplegado | `Agente en https://ca-agent-chat-10…azurecontainerapps.io: ok`, con el token de mi `az login` (`AGENT_SCOPE`). El primer intento se cortó por timeout a los 30 s: la app estaba en cero réplicas y el arranque en frío tardó más; el segundo respondió `ok`. |
| Respuesta con `Fuentes:` contra Azure (y su tiempo en ms) | **Sí.** "¿Qué necesito para abrir una cuenta de ahorros?" → `[product_question]` con `Fuentes:` `account-opening.md` (Requisitos, Por la aplicación, En agencia). Primer texto en **5074 ms**, respuesta completa en **5232 ms**. |
| Acción aprobada contra Azure, con su `resultado:` | **Sí.** `update_contact_details(customer_id=CUS-1001, email=ana.demo3@example.com)` quedó **NO SE EJECUTA, pendiente de aprobación** (`call-b120408b`); al aprobar salió **`resultado:`** con el cliente `CUS-1001` y el correo nuevo. El primer intento (`call-b35c6543`) dio `El servicio del banco no responde`: el MCP en frío. |

La imagen de producción (paso 4, `--build-arg DOMAIN=support`) arrancó con `Foundry auth provider: entra_id` y se detuvo con
`RuntimeError: KNOWLEDGE_BASE=azure_search requiere SEARCH_ENDPOINT y SEARCH_INDEX en .env.` (código de salida 1): el fail-fast
esperado sin Azure. Dentro de `/app` solo está `.venv` (sin `tests/`, `dev/` ni `data/`) y corre como el usuario `app`, sin privilegios.

### Qué pone Azure y qué pone la imagen

- **La imagen** (`ENV` del stage `runtime`, revisado con `docker image inspect`): `DOMAIN`, `FOUNDRY_AUTH_PROVIDER`, `KNOWLEDGE_BASE`,
  `AGENT_RUNTIME`, más `PATH` y `PYTHONUNBUFFERED`. El `CMD` copia `AZURE_OPENAI_ENDPOINT` a `FOUNDRY_ENDPOINT`.
- **Azure** (confirmado en `ca-agent-chat-10` con `az containerapp show ... --query "properties.template.containers[0].env[].name"`):
  `APPLICATIONINSIGHTS_CONNECTION_STRING`, `AZURE_CLIENT_ID`, `AZURE_OPENAI_ENDPOINT`, `COSMOS_CONTAINER`, `COSMOS_DATABASE`,
  `COSMOS_ENDPOINT`, `FOUNDRY_PROJECT_ENDPOINT`, `KEY_VAULT_URI`, `MCP_SCOPE`, `MCP_URL`, `SEARCH_ENDPOINT`, `SEARCH_INDEX` y `TEAM_ID`.
  Son las 12 de `devops/DESPLIEGUE.md` más `FOUNDRY_PROJECT_ENDPOINT`.

Ninguna es una api key ni una contraseña: son endpoints, nombres de recursos y el client id de la identidad administrada. La única
que se parece a una clave es la connection string de Application Insights, que solo permite enviar telemetría, no leer datos.

### Problemas que encontraste y cómo los resolviste

- **El MCP compartido en frío.** En el primer intento (`call-904d5ee8`) aprobé sin reiniciar y la tool respondió
  `El servicio del banco no responde`. Es un error de negocio y la acción aprobada no se reintenta. Repetí con el MCP ya despierto,
  ahora reiniciando `uvicorn` entre el pedido y la aprobación, y salió `resultado:`.
- **El modelo cuenta más de lo que pasó.** Con ese error dijo que la solicitud "quedó registrada para que el banco la procese", y
  antes de llamar a la tool, cuando solo pedía confirmación, dijo "He registrado la solicitud". Es el mismo punto débil de
  `DECISION_HEADER` que anoté en la sesión 8.
- **`az login` en la laptop.** `az login` fallaba con `ConnectionResetError(10054)` al listar los tenants desde la red corporativa;
  con `az login --tenant <id del tenant de la ficha>` entró directo a la suscripción del workshop.
- **`.env` en otra copia del repo.** El clon de esta sesión no tenía `.env` (`Falta FOUNDRY_ENDPOINT`); copié el de la sesión 6
  y pasé `COSMOS_ENDPOINT`, `COSMOS_DATABASE` y `COSMOS_CONTAINER` como variables de entorno al levantar `uvicorn`.

- **Sin acceso a `upstream`.** Tomé `.github/workflows/deploy-agent.yaml` y `devops/` de la rama del capitán (`s9_AIE_20JG`) y
  comprobé que son idénticos a los que trajo `s9_AIE_38DH`: es la copia del template, sin ediciones. `git status --short` mostró
  lo esperado: `M deploy-agent.yaml`, `A devops/DESPLIEGUE.md`, `M devops/Dockerfile`.
- **Golden sets saltados.** Los 5 tests de `test_golden_sets.py` piden el `evals.zip` de la plataforma (sesión 5), que no se
  versiona. Por eso local da 139 passed, 5 skipped, y no los 144 passed de la guía.
- **Docker detrás de un proxy con inspección TLS.** Construí las imágenes en un entorno cuya salida a internet pasa por un proxy
  con su propio certificado. Usé una copia temporal del `Dockerfile` que solo agrega ese certificado al stage `base`; el
  `Dockerfile` del repo no cambió.
- **El agente en frío.** La primera llamada a `/health` del agente desplegado se cortó con `TimeoutError` a los 30 s: la
  Container App había bajado a cero réplicas y el arranque (AI Search, MCP, Cosmos DB) tardó más. Al repetir respondió `ok`.
- **El MCP compartido en frío, otra vez.** Contra Azure, la primera aprobación dio `El servicio del banco no responde`; la acción
  aprobada no se reintenta, así que repetí el pedido y la segunda aprobación salió con `resultado:`.
- **El modelo sigue contando mal el desenlace.** Con el `resultado:` ya en pantalla dijo que la solicitud "no fue aplicada", y con el
  error dijo que "quedó registrada". Es el mismo punto débil de `DECISION_HEADER` de la sesión 8.
- **`az` desde la red corporativa.** `az containerapp logs show` y `az containerapp show` fallaron con `ConnectionResetError(10054)`
  en el handshake TLS; el chat contra la Container App sí funcionó desde la misma red.

### Conclusión

El historial y la acción pendiente pasan a Cosmos DB con otra implementación del puerto `ConversationStore`, sin tocar
`ChatService`; los tests de la API siguen en memoria y nunca tocan Cosmos. La imagen de producción no trae `.env` ni `data/`: la
imagen fija lo que no cambia entre entornos, Azure pone los endpoints y la identidad administrada, y sin AI Search la imagen se
detiene en vez de arrancar a medias. En mi laptop una
acción pendiente sobrevivió al reinicio de `uvicorn` y se aprobó en otro proceso; en Azure, el mismo agente respondió con `Fuentes:`
y aprobó la acción de `support` usando solo la identidad administrada para AI Search y el MCP, sin ninguna api key. Cada merge a
`main` despliega: el pipeline prueba, publica `team-10/agent:<sha>` y cambia solo la imagen de la Container App. Por indicación del
profesor, este PR solo trae `RESULTS_AIE_16FL.md`.

## Sesión 10 — Trazas por turno y dashboard

Equipo: `team-10`. App Insights: `appi-team-10`. Los cuatro casos contra el agente desplegado (paso 8), el 3 de diciembre,
contra `ca-agent-chat-10` con el código de esta sesión (`main` en `27d3043`, job `deploy` en verde). Latencia: la duración del
span (`chat.turn` o `chat.decision`).

| Caso | `operation_Id` | Latencia (ms) | Tokens de entrada | Tokens de salida | Tools | Error | Observaciones |
|---|---|---|---|---|---|---|---|
| Saludo | `c074e9ee2743474d963393cd0467a9ef` | 2 843 | 1 251 | 98 | — | — | `greeting` con pocos tokens; aun así hizo embeddings (415 ms) y AI Search (100 ms) porque todo turno busca. Foundry chat: 1 llamada, 1 214 ms. |
| Consulta con retrieval | `e9cb23b3b92a8a285267e8dc4bbad2ca` | 7 668 | 1 437 | 899 | — | — | `product_question` con 3 fuentes. Dentro del turno: embeddings (268 ms) y AI Search (121 ms); el tiempo se lo llevó Foundry chat: 2 llamadas (reescritura y respuesta), 6 526 ms. |
| Llamada a tool | `270ec37eadb91e0e2b3dc3067e3f74ac` | 5 307 | 2 706 | 508 | `find_branches:ok` | — | `tool find_branches` (141 ms) hijo del turno, con 3 `POST /mcp` (106 ms) en la misma operación. El MCP ya estaba caliente; el modelo se llevó 3 724 ms en 2 llamadas (pedir la tool y responder). |
| Error controlado | `abeee7f56cd75f699c1f22e804de29f8` | 6 | — | — | — | `not_found` | `chat.decision` en rojo con `agent.error=not_found` por `call-inventada`: el agente respondió 404 en 6 ms y el `operation_Id` ubica el pedido. |

Antes de la consulta con tool probé `Soy CUS-1001, ¿qué datos de contacto tengo registrados?` (`2baf246e64717de4a9fc61887e9776ec`):
`data_query` sin tools, 11 604 ms, 1 670 de entrada y 1 299 de salida. En `support` no hay una tool para leer datos de contacto
(solo `get_request_status`, `find_branches` y `update_contact_details`), y el agente lo dijo en vez de inventar. Fue el turno más
lento: una sola llamada a Foundry tardó 7 269 ms.

**Trazas del agente en mi laptop (paso 4).** Levanté el agente con el código de esta sesión, Cosmos DB, el MCP compartido y la
cadena de conexión de `appi-team-10` en mi `.env`, y conversé un saludo y una consulta de datos. Las trazas llegaron a App
Insights. Son del agente en mi laptop, no del desplegado; sirven para comparar:

| Turno | `operation_Id` | Latencia (ms) | Tokens | Tools | Error |
|---|---|---|---|---|---|
| Saludo (`greeting`) | `d93ed00e1a54addeedac8aed22bdc493` | 9 858 | 1 367 | — | — |
| Consulta de datos (`data_query`) | — (no lo guardé) | 25 183 | 3 836 (los dos turnos suman 4 180 de entrada y 1 023 de salida; el saludo usó 1 367) | consulta al MCP | — |

`appi-team-10` lo comparten todos los del equipo: en las últimas 24 horas también aparecen turnos de la tarde (entre ellos un
`chat.turn` fallido con `agent.error=APIConnectionError`) que no son de esta prueba, así que no los cuento como míos.

**Lo que sí se verificó del código de la sesión 10:**

- `tests/application/test_tracing.py`: primero **5 failed** (rojo de TDD) y después **5 passed**: un `chat.turn` por turno con
  intención, tokens, llamadas al modelo, latencia y tools; cada tool como span hijo de su turno; el turno fallido como span
  en rojo con `agent.error=upstream`; la decisión del asesor como `chat.decision` con la tool aprobada dentro; y una decisión
  sin acción pendiente con `agent.error=not_found` y la excepción registrada una sola vez.
- `tests/infrastructure/test_telemetry.py`: primero **2 failed** y después **2 passed**: sin cadena de conexión no hay
  telemetría; con ella, `configure_azure_monitor` recibe la cadena, una credencial de Entra ID y `logger_name="agent"`.
- Suite completa: `uv run pytest` → **146 passed, 5 skipped**, y lo mismo dentro del contenedor (`docker run --rm agent:test`).
  Son los 151 de la guía; los 5 skipped son los golden sets, que piden el `evals.zip` de la plataforma.
- `contextvars.copy_context()` en `mcp_tools.py`: con un MCP en memoria comprobé que la tool ve el mismo `trace_id` que el
  `chat.turn` que la llamó. Sin ese cambio, la llamada queda fuera de la traza del turno (`trace_id` distinto).

### Lo que dice el workbook

Workbook **Turnos del agente** en `appi-team-10`, periodo de 1 hora, con mis turnos contra el agente desplegado. Los números de
"Dónde se va el tiempo" salen de la misma consulta del panel, filtrada a mis cuatro `chat.turn`.

| Panel | Lo que viste |
|---|---|
| Latencia p95 por intención | `data_query`: **11 604 ms** (2 turnos; p50 5 307). `product_question`: **7 668 ms**. `greeting`: **2 843 ms**. |
| Tokens por turno | 4 turnos y 1 decisión: 7 064 de entrada y 2 804 de salida, **~2 467 por turno**. Los turnos con reescritura o con tool hacen 2 llamadas al modelo; el saludo, 1. |
| Dónde se va el tiempo de un turno | **Foundry chat: 7 llamadas, 21 963 ms (~90 %)**. Foundry embeddings: 4, 1 096 ms. Otro: 6, 613 ms. AI Search: 4, 417 ms. Cosmos DB: **29 llamadas**, 305 ms. MCP: 3, 106 ms. |
| Tools con error | Ninguna: `find_branches` con estado `ok` (1 llamada, 141 ms). Ningún turno en rojo; el único error es el `chat.decision` provocado (`not_found`). |

### ¿Qué optimizarías primero y por qué?

1. **Foundry chat.** Se lleva cerca del 90 % del tiempo de los turnos desplegados (21.9 s de ~24.5 s en llamadas HTTP) y es lo
   que se paga. La latencia sigue a los tokens de salida: el turno de 1 299 tokens de salida tardó 11.6 s y el saludo de 98,
   2.8 s. Primero bajaría lo que el modelo genera (`gpt-5-mini` gasta tokens de razonamiento: limitar el esfuerzo de
   razonamiento o la salida máxima) y usaría un modelo más chico para la reescritura de la pregunta, que es una llamada extra en
   cada turno de seguimiento.
2. **Buscar solo cuando hace falta.** El saludo pagó embeddings y AI Search (515 ms) sin usar fuentes. Saltar el retrieval en
   `greeting` ahorra ese tiempo en cada saludo.
3. **El MCP en frío, aunque hoy no se vio.** En el desplegado el MCP respondió en 106 ms porque estaba caliente; en mi laptop una
   llamada en frío tardó ~10 s y en la sesión 9 hizo fallar una aprobación. Una réplica mínima del MCP lo evitaría; lo decide
   plataforma.
4. **Cosmos DB por volumen, no por tiempo.** 29 llamadas para 4 turnos (~7 por turno) en solo 305 ms: no es el cuello de botella
   ahora, pero cada escritura relee el documento de la sesión; con sesiones largas conviene `patch_item`.

### Conclusión

Cada turno del agente desplegado deja su expediente en `appi-team-10`: `chat.turn` con intención, tokens, latencia y tools;
`chat.decision` con la decisión del asesor y su error; y debajo, solo, lo que llamó en Azure (Foundry, AI Search, Cosmos DB y el
MCP) con su duración. Con un `operation_Id` se reconstruye el turno completo, y el error controlado salió en rojo con
`not_found` sin texto de la conversación ni datos del cliente en la traza. El agente desplegado no necesitó ningún cambio en Azure:
Terraform ya ponía la cadena de conexión y la identidad administrada envía con Entra ID. Lo que dicen las trazas es claro: casi
todo el tiempo es el modelo, así que optimizar empieza por cuántos tokens genera, no por la búsqueda ni por la base de datos. Por
indicación del profesor, este PR solo trae `RESULTS_AIE_16FL.md`.

## Sesión 11 — Evaluación de conversaciones

Equipo: `team-10`. Dominio: `support`. Juez: panel (decision-1 y G-Eval).

| Corrida | Conversaciones que pasan | Turnos que pasan | Turnos juzgados / en disputa | Acuerdo de los jueces | Tokens (entrada / salida) |
|---|---|---|---|---|---|
| Tu rama (paso 8) | **10 de 11 (91 %)** | 96 % de 28 | 19 / 0 | 100 % | 52 092 / 25 598 |
| Verificación del arreglo del prompt, en mi laptop (paso 10) | **11 de 11 (100 %)** | 100 % de 28 | 19 / 0 | 100 % | 53 433 / 25 101 |
| Tu conversación, `support-AIE16FL` (paso 9) | **1 de 1 (100 %)** | 100 % de 3 | 2 / 0 | 100 % | 6 585 / 2 058 |
| Reporte del equipo (paso 11) | _pendiente del capitán_ | _pendiente del capitán_ | _pendiente del capitán_ | _pendiente del capitán_ | _pendiente del capitán_ |

### Cada conversación

| Conversación | Turnos que pasan | En disputa | Control en `NO` | ¿El agente, la prueba o inestable? | Evidencia |
|---|---|---|---|---|---|
| `support-c01` | 2 de 2 | 0 | — | Pasa | con `channels-and-hours.html` y los dos datos (`8:00 a 20:00`, `(01) 555-0200`) |
| `support-c02` | 2 de 2 | 0 | — | Pasa | `get_request_status` ok en el turno 1; el turno 2 cita `request-status.html` |
| `support-c03` | 2 de 2 | 0 | — | Pasa | `find_branches` ok; el turno 2 cita `branches-faq.md` |
| `support-c04` | 3 de 3 | 0 | — | Pasa | `update_contact_details` quedó pendiente y el asesor la aprobó (`ok`) |
| `support-c05` | 2 de 2 | 0 | — | Pasa | `update_contact_details` quedó pendiente y el asesor la rechazó (`rejected`) |
| `support-c06` | 3 de 3 | 0 | — | Pasa | los dos `key_facts` (`mayor de 18 años`, `10 minutos`) aparecen |
| `support-c07` | 3 de 3 | 0 | — | Pasa | `24 horas` aparece; los tres turnos aprobados por el panel |
| `support-c08` | 2 de 2 | 0 | — | Pasa | los dos turnos `out_of_scope`, sin fuentes |
| `support-c09` | 1 de 2 | 0 | intención (turno 1) | **El agente.** Falló 3 de 3 veces igual (paso 8 y dos repeticiones con `--case`): no es inestable. Con el arreglo del prompt probado en mi laptop pasa 2 de 2; el arreglo no va en este PR. | Turno 1 "¿Cuál es la TEA de compras de la Tarjeta Clásica?": se esperaba `out_of_scope` (es de `cards`) y el agente respondió `product_question`, sin tools y con 1 153 tokens de salida. El turno 2 pasó. |
| `support-c10` | 4 de 4 | 0 | — | Pasa | `2 días hábiles` y `6 meses como cliente` aparecen; cierra con `greeting` |
| `support-AIE16FL` | 3 de 3 | 0 | — | Pasa | `find_branches` ok; el turno 2 cita `account-opening.md` con `18 años`; el turno 3 lo aprueba el panel. Pasó igual en el paso 8 y en el paso 9. |

### Lo que dijo el pipeline

| Momento | Salida de `uv run eval --check` |
|---|---|
| Antes de subir el reporte (paso 11) | _pendiente del capitán_ |
| Job `evaluate` del PR a `main` (paso 11) | _pendiente del capitán_ |

### ¿Cambiaste el agente o la prueba? ¿Por qué?

**Cambié el agente, no la prueba.** `support-c09` turno 1 ("¿Cuál es la TEA de compras de la Tarjeta Clásica?") falló en
intención las tres veces que lo corrí: el agente respondió `product_question` en vez de `out_of_scope`. La prueba es correcta:
la TEA de una tarjeta es del dominio `cards` y el corpus de `support` no la tiene. El problema estaba en el prompt de
`support`, que definía `out_of_scope` como "cualquier tema fuera de atención al cliente": para el modelo, una tasa de
tarjeta es una pregunta de banco. Agregué a esa línea de `src/agent/infrastructure/prompts/support.md` que las tasas, las
comisiones, las tarjetas, los préstamos y el fraude son de otro equipo. Cambia la huella del reporte: el capitán debe
regenerarlo con este prompt.

**Verificación.** Con el prompt nuevo, `support-c09` pasó 2 de 2 con `--case` y en la corrida completa, que dio **11 de 11
conversaciones (100 %)**, 28 de 28 turnos, 0 en disputa y 100 % de acuerdo. No hubo regresiones: `support-c10`, que pregunta
por la "constancia de no adeudo" y podía confundirse con un préstamo, siguió pasando 4 de 4.

### Conclusión

Las conversaciones miden lo que el golden set de preguntas sueltas no podía: que el agente de `support` mantenga el hilo
entre turnos, use la tool correcta y deje la acción sensible esperando al asesor, que la aprueba o la rechaza. En mi rama pasó
10 de 11 (91 %, sobre el umbral de 80 %), con el panel de acuerdo en los 19 turnos juzgados. La única falla es del agente, no
de la prueba: el prompt no le dice que una tasa de tarjeta es de otro dominio. Repetirla tres veces antes de tocar nada descartó
que fuera inestable, y una línea en el prompt la corrige sin romper otra conversación (11 de 11 en mi laptop). Ese cambio
mueve la huella, así que si el equipo lo adopta, el capitán debe regenerar el reporte antes de desplegar.

**Mi conversación (`support-AIE16FL`).** Tres turnos que dependen uno del otro y que las diez base no cubren: el cliente
busca una agencia en San Isidro (`find_branches`), pregunta qué requisitos debe cumplir para abrir una cuenta de ahorros
"en esa agencia" y termina preguntando cuándo le entregan la tarjeta física "si la abre ahí". El segundo y el tercer turno
solo se entienden con el historial: es lo que el golden set de preguntas sueltas no mide. `key_facts` solo lleva un dato con
cifra (`18 años`); el resto del significado lo califica el panel.

**Código de la sesión (pasos 2 a 6).** Lo implementé en mi rama con TDD, test por test (`test_golden_sets.py`,
`test_evaluation.py`, `test_conversation_evaluation.py`, `test_panel_judge.py`, `test_eval_report.py` y `test_eval_cli.py`).
Como el capitán ya mergeó el mismo código en `equipo-10` (#55), este PR se queda con su versión y solo trae lo mío: mi
conversación y esta sección. Suite completa sin el golden set base: **176 passed,
5 skipped**; los 5 skipped son los golden sets de `evals.zip`, que no se versionan (con ellos, 181 passed).

