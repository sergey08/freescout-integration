# Validation

## What the automated validation proves

`tests/mock_freescout.py` is a mock of the FreeScout API that follows
the documented shapes at <https://api-docs.freescout.net/> and serves
them over real HTTP on localhost. `tests/test_validation_e2e.py` runs
the real coordinator against it and checks:

- Mailbox listing works and a wrong API key is rejected
  (`X-FreeScout-API-Key` header authentication).
- Per-mailbox counts (active, pending, unassigned, urgent) match the
  seeded data, using the documented filters and `page.totalElements`.
- The first polling cycle only sets a baseline: no events for tickets
  that already existed.
- A ticket created between cycles fires exactly one
  `freescout_new_conversation` event with minimal data. The mock
  returns subject, preview and customer fields like the real API, and
  the tests prove none of them reach the event.
- Later cycles do not re-fire, a simulated restart with persisted
  storage does not re-alert, and several tickets in one cycle report
  the correct `count_in_cycle`.
- Mailbox selection filters both counts and events.
- An HTTP 500 or a timeout fails the cycle as `UpdateFailed`: no
  event fires, the seen set is untouched, Home Assistant marks the
  sensors unavailable until the next successful poll, and a ticket
  created during the outage alerts exactly once after recovery.
- A rejected key during polling raises `ConfigEntryAuthFailed`, so
  Home Assistant asks for re-authentication instead of failing silently.

## What it does not prove

The mock implements the *documented* API. It cannot prove that a real
instance behaves identically. Still unvalidated until a real instance
is used:

- The exact response shape of the installed API & Webhooks module
  version (fields, pagination, error bodies).
- What a personal API key can actually see: which mailboxes, and
  whether counts match the FreeScout UI for that user.
- Priority names if the instance renamed its levels in
  `APP_PRIORITIES` (the urgent count matches `High,Urgent`).
- Behaviour under real latency, TLS, reverse proxies and rate limits.
- The config flow and sensors inside a real Home Assistant.

## Real-instance validation checklist

Pick one route, in this order of preference:

1. **A test instance of the organisation** (for example a DCL test
   FreeScout) that already has the API & Webhooks module. No extra
   licence needed if the module is already licensed there.
2. **A disposable instance with its own module licence.** The
   API & Webhooks module is paid per instance (about US$12.99 at the
   time of writing) and development/production need separate
   licences, so a throwaway instance needs its own.
3. **Read-only against production**, only with a personal API key and
   explicit permission from the organisation to connect it to a home
   Home Assistant. Never use the global administrator key.

Then, in Home Assistant with the integration installed from this
repository as a custom repository:

1. Add the integration with the instance URL and a personal API key.
   You should see it accepted; with a deliberately wrong key you
   should see an authentication error, not a crash.
2. Check one device per mailbox with active/pending/unassigned/
   urgent sensors, and compare each count with the FreeScout UI.
   They must match for the key's user.
3. Wait one polling interval with no new tickets: no event, no voice
   alert (baseline).
4. Create a test ticket in a watched mailbox. Within one polling
   interval you should get exactly one `freescout_new_conversation`
   event (Developer tools → Events) and, with the README automation,
   one voice alert on the phone that says only the mailbox and
   priority, plus the parallel notification.
5. Wait two more intervals: no repeated alert.
6. Restart Home Assistant, wait one interval: no repeated alert.
   Create another test ticket: exactly one new alert.
7. Create three test tickets at once: the grouped alert reports
   three, not three separate voice alerts.
8. Temporarily break connectivity (or revoke the key in a test
   instance): sensors become unavailable or Home Assistant asks for
   re-authentication; after recovery, no duplicate alerts.

### Criteria to publish beta 0.1.0-beta.1

- All checklist steps pass on a real instance, with counts matching
  the FreeScout UI.
- No subject or customer data visible in states, attributes, events
  or logs.
- CI green (tests, hassfest, Marketplace validation).
- README in English and Spanish updated with the validated state.

---

# Validación

## Qué prueba la validación automática

`tests/mock_freescout.py` es un simulador de la API de FreeScout que
sigue las formas documentadas en <https://api-docs.freescout.net/> y
las sirve por HTTP real en localhost. `tests/test_validation_e2e.py`
ejecuta el coordinador real contra él y comprueba:

- El listado de buzones funciona y una clave incorrecta se rechaza
  (autenticación con la cabecera `X-FreeScout-API-Key`).
- Los conteos por buzón (activos, pendientes, sin asignar, urgentes)
  coinciden con los datos sembrados, usando los filtros documentados
  y `page.totalElements`.
- El primer ciclo solo establece la línea base: sin eventos por
  tickets que ya existían.
- Un ticket creado entre ciclos dispara exactamente un evento
  `freescout_new_conversation` con datos mínimos. El simulador
  devuelve asunto, vista previa y cliente como la API real, y los
  tests prueban que ninguno llega al evento.
- Los ciclos siguientes no repiten el aviso, un reinicio simulado con
  almacenamiento persistente no reavisa, y varios tickets en un ciclo
  informan el `count_in_cycle` correcto.
- La selección de buzones filtra conteos y eventos.
- Un HTTP 500 o un timeout hace fallar el ciclo como `UpdateFailed`:
  no se dispara evento, el conjunto de vistos no se toca, Home
  Assistant marca los sensores como no disponibles hasta la siguiente
  consulta correcta, y un ticket creado durante el corte avisa
  exactamente una vez al recuperarse.
- Una clave rechazada durante la consulta eleva
  `ConfigEntryAuthFailed`, así que Home Assistant pide
  reautenticación en lugar de fallar en silencio.

## Qué no prueba

El simulador implementa la API *documentada*. No puede probar que una
instancia real se comporte igual. Hasta usar una instancia real queda
sin validar:

- La forma exacta de respuesta de la versión instalada del módulo
  API & Webhooks (campos, paginación, cuerpos de error).
- Qué puede ver realmente una clave personal: qué buzones, y si los
  conteos coinciden con la interfaz de FreeScout para ese usuario.
- Los nombres de prioridad si la instancia renombró sus niveles en
  `APP_PRIORITIES` (el conteo de urgentes busca `High,Urgent`).
- El comportamiento con latencia real, TLS, proxies inversos y
  límites de velocidad.
- El flujo de configuración y los sensores dentro de un Home
  Assistant real.

## Checklist de validación con instancia real

Elige una vía, en este orden de preferencia:

1. **Una instancia de pruebas de la organización** (por ejemplo un
   FreeScout de pruebas de DCL) que ya tenga el módulo
   API & Webhooks. Sin licencia extra si el módulo ya está
   licenciado allí.
2. **Una instancia desechable con su propia licencia del módulo.** El
   módulo API & Webhooks es de pago por instancia (unos 12,99 $ al
   escribir esto) y desarrollo y producción necesitan licencias
   separadas, así que una instancia temporal necesita la suya.
3. **Solo lectura contra producción**, solo con clave personal y
   permiso expreso de la organización para conectarla a un Home
   Assistant doméstico. Nunca la clave global de administrador.

Después, en Home Assistant con la integración instalada desde este
repositorio como repositorio personalizado:

1. Añade la integración con la URL de la instancia y una clave
   personal. Debe aceptarla; con una clave errónea a propósito debe
   mostrar error de autenticación, no un fallo genérico.
2. Comprueba un dispositivo por buzón con sensores de activos,
   pendientes, sin asignar y urgentes, y compara cada conteo con la
   interfaz de FreeScout. Deben coincidir para el usuario de la clave.
3. Espera un intervalo de consulta sin tickets nuevos: sin evento y
   sin alerta de voz (línea base).
4. Crea un ticket de prueba en un buzón vigilado. En menos de un
   intervalo debes recibir exactamente un evento
   `freescout_new_conversation` (Herramientas de desarrollador →
   Eventos) y, con la automatización del README, una alerta de voz
   en el móvil que diga solo buzón y prioridad, más la notificación
   en paralelo.
5. Espera dos intervalos más: sin aviso repetido.
6. Reinicia Home Assistant y espera un intervalo: sin aviso repetido.
   Crea otro ticket de prueba: exactamente un aviso nuevo.
7. Crea tres tickets de prueba a la vez: el aviso agrupado informa
   tres, no tres alertas de voz separadas.
8. Rompe temporalmente la conectividad (o revoca la clave en una
   instancia de pruebas): los sensores pasan a no disponibles o Home
   Assistant pide reautenticación; al recuperarse, sin avisos
   duplicados.

### Criterios para publicar la beta 0.1.0-beta.1

- Todos los pasos del checklist pasan en una instancia real, con
  conteos coincidiendo con la interfaz de FreeScout.
- Sin asunto ni datos de cliente visibles en estados, atributos,
  eventos ni registros.
- CI en verde (tests, hassfest, validación Marketplace).
- README en inglés y español actualizado con el estado validado.
