# FreeScout for Home Assistant

Read-only Home Assistant integration for [FreeScout](https://freescout.net/):
per-mailbox ticket counters and a `freescout_new_conversation` event for
every genuinely new ticket, so an automation can announce it — for example
with a voice alert on your phone the moment a ticket arrives.

Home Assistant polls FreeScout (outgoing requests only). No ports are opened,
no webhooks are received, and nothing is ever written back to FreeScout.

> **Status:** early development (0.1.0, not yet released). The code is covered
> by offline tests but has not yet been validated against a real FreeScout
> instance. It is not in the default Marketplace catalog yet.

## Features

- Sensors per mailbox: active, pending, unassigned, and high/urgent tickets.
- `freescout_new_conversation` event for each new ticket, with minimal data
  (conversation id and number, mailbox, status, priority, and how many new
  tickets arrived in the same polling cycle). No subject, customer or message
  content is exposed.
- The first polling cycle only sets a baseline: old tickets never fire events.
  Seen ticket IDs are persisted, so restarts do not repeat alerts.
- Configurable polling interval (60 seconds by default) and mailbox selection.
- English and Spanish UI.

## Requirements

- A FreeScout instance with the **API & Webhooks** module installed.
- A **personal** API key from *Manage » API & Webhooks* in FreeScout. Do not
  use the global administrator key: a personal key acts as your agent and can
  be revoked without affecting anyone else.
- Home Assistant reachable to the FreeScout instance over HTTPS (or HTTP on a
  trusted network).

## Installation (Marketplace, custom repository)

This integration is not in the default Marketplace catalog yet, so add it as a
custom repository:

1. In Home Assistant, open **Marketplace** and choose *Custom repositories*
   from the menu.
2. Add `https://github.com/sergey08/freescout-integration` with category
   **Integration**.
3. Install **FreeScout** and restart Home Assistant.
4. Go to *Settings » Devices & services » Add integration » FreeScout* and
   enter your FreeScout URL and personal API key.

## Configuration

- **FreeScout URL**: base address of the instance, for example
  `https://support.example.org`.
- **Personal API key**: sent in the `X-FreeScout-API-Key` header, never in the
  URL.
- **Options** (after setup): polling interval in seconds, and which mailboxes
  to watch. Leave the mailbox list empty to watch every mailbox the key can
  see. Only watched mailboxes get sensors and new-ticket events.

## Sensors

For every watched mailbox, a *FreeScout \<mailbox\>* device with:

| Sensor | Meaning |
| --- | --- |
| Active tickets | Conversations with status `active` |
| Pending tickets | Conversations with status `pending` |
| Unassigned tickets | Active or pending conversations with no assignee |
| High and urgent tickets | Active or pending conversations whose priority is `High` or `Urgent` (FreeScout's default priority names; if your instance renamed its levels in `APP_PRIORITIES`, this counter can read 0) |

There is intentionally no "assigned to me" sensor yet: the documented API
does not say which user a personal API key belongs to, so the integration
cannot count that reliably without guessing.

## New-ticket event

Every genuinely new active/pending ticket fires:

```yaml
event_type: freescout_new_conversation
event_data:
  config_entry_id: <entry id>
  conversation_id: 1234
  number: 56
  mailbox_id: 1
  mailbox_name: Support
  status: active
  priority: Urgent
  priority_id: 4
  count_in_cycle: 1
```

### Voice alert on your phone (example)

This automation speaks on an Android phone through the Home Assistant
companion app and also posts a normal notification. `mode: single` plus the
short delay groups several tickets arriving together into one announcement
instead of speaking once per ticket. Replace `notify.mobile_app_your_phone`
with your phone's notify service and adjust the link to your instance.

```yaml
automation:
  - alias: "FreeScout: voice alert for new ticket"
    mode: single
    trigger:
      - platform: event
        event_type: freescout_new_conversation
    action:
      - action: notify.mobile_app_your_phone
        data:
          message: TTS
          data:
            ttl: 0
            priority: high
            media_stream: alarm_stream
            tts_text: >-
              {% if trigger.event.data.count_in_cycle > 1 %}
                {{ trigger.event.data.count_in_cycle }} new tickets in FreeScout
              {% else %}
                New {{ trigger.event.data.priority }} ticket in
                {{ trigger.event.data.mailbox_name }}
              {% endif %}
      - action: notify.mobile_app_your_phone
        data:
          title: "New FreeScout ticket"
          message: >-
            Ticket #{{ trigger.event.data.number }} in
            {{ trigger.event.data.mailbox_name }}
            ({{ trigger.event.data.priority }})
          data:
            url: "https://support.example.org/conversation/{{ trigger.event.data.conversation_id }}"
      - delay: "00:00:10"
```

`media_stream: alarm_stream` makes the voice alert sound even when the media
volume is low; use `alarm_stream_max` to speak at maximum alarm volume and
restore it afterwards. By design the spoken text contains no subject or
customer name, so it is safe to hear in public.

## Privacy and safety

- Read-only: the client only performs `GET` requests. Creating, assigning or
  closing tickets from Home Assistant is out of scope for this version.
- Subjects, previews, customer data and message content returned by the API
  are discarded while parsing; they never reach states, attributes or events.
- Polling is outgoing from Home Assistant; no inbound webhook endpoint is
  exposed and no port needs to be opened.
- Before connecting a work instance to a home Home Assistant, make sure your
  organisation allows it, and validate first against a test instance.

## Limitations

- Alert latency is bounded by the polling interval (up to ~60 seconds by
  default). Instant delivery would need an inbound webhook, which this
  integration deliberately avoids.
- Detection looks at the 100 most recently created active/pending tickets per
  cycle; more than 100 new tickets while Home Assistant is down would not all
  fire events (the counters still reflect reality).
- Customer replies to existing tickets do not fire events yet; only new
  tickets do.
- Not yet validated against a real FreeScout instance; it is validated
  end to end against a mock of the documented API. See
  [docs/VALIDATION.md](docs/VALIDATION.md) for what that proves, what
  it does not, and the real-instance checklist.

## License

MIT. See [LICENSE](LICENSE).

---

# FreeScout para Home Assistant

Integración de solo lectura de Home Assistant para
[FreeScout](https://freescout.net/): contadores de tickets por buzón y un
evento `freescout_new_conversation` por cada ticket realmente nuevo, para que
una automatización lo anuncie, por ejemplo con una alerta de voz en tu móvil
en cuanto entra un ticket.

Home Assistant consulta FreeScout (solo peticiones salientes). No se abre
ningún puerto, no se reciben webhooks y nunca se escribe nada en FreeScout.

> **Estado:** desarrollo temprano (0.1.0, aún sin publicar). El código está
> cubierto por tests sin conexión, pero todavía no se ha validado contra una
> instancia real de FreeScout. Aún no está en el catálogo por defecto del
> Marketplace.

## Características

- Sensores por buzón: tickets activos, pendientes, sin asignar y altos/urgentes.
- Evento `freescout_new_conversation` por cada ticket nuevo, con datos
  mínimos (id y número de conversación, buzón, estado, prioridad y cuántos
  tickets nuevos entraron en el mismo ciclo). No se expone asunto, cliente ni
  contenido del mensaje.
- El primer ciclo de consulta solo fija la línea base: los tickets antiguos
  nunca disparan eventos. Los IDs vistos se guardan, así que los reinicios no
  repiten avisos.
- Intervalo de consulta configurable (60 segundos por defecto) y selección de
  buzones.
- Interfaz en inglés y español.

## Requisitos

- Una instancia de FreeScout con el módulo **API & Webhooks** instalado.
- Una clave API **personal** de *Manage » API & Webhooks* en FreeScout. No uses
  la clave global de administrador: la personal actúa como tu agente y se
  puede revocar sin afectar a nadie más.
- Que Home Assistant pueda llegar a la instancia de FreeScout por HTTPS (o
  HTTP en una red de confianza).

## Instalación (Marketplace, repositorio personalizado)

Esta integración aún no está en el catálogo por defecto del Marketplace, así
que hay que añadirla como repositorio personalizado:

1. En Home Assistant, abre **Marketplace** y elige *Repositorios
   personalizados* en el menú.
2. Añade `https://github.com/sergey08/freescout-integration` con categoría
   **Integración**.
3. Instala **FreeScout** y reinicia Home Assistant.
4. Ve a *Ajustes » Dispositivos y servicios » Añadir integración » FreeScout*
   e introduce la URL de tu FreeScout y tu clave API personal.

## Configuración

- **URL de FreeScout**: dirección base de la instancia, por ejemplo
  `https://support.example.org`.
- **Clave API personal**: se envía en la cabecera `X-FreeScout-API-Key`, nunca
  en la URL.
- **Opciones** (tras la instalación): intervalo de consulta en segundos y qué
  buzones vigilar. Deja la lista de buzones vacía para vigilar todos los que
  ve la clave. Solo los buzones vigilados tienen sensores y eventos de ticket
  nuevo.

## Sensores

Por cada buzón vigilado, un dispositivo *FreeScout \<buzón\>* con:

| Sensor | Significado |
| --- | --- |
| Tickets activos | Conversaciones con estado `active` |
| Tickets pendientes | Conversaciones con estado `pending` |
| Tickets sin asignar | Conversaciones activas o pendientes sin asignado |
| Tickets altos y urgentes | Conversaciones activas o pendientes con prioridad `High` o `Urgent` (nombres por defecto de FreeScout; si tu instancia renombró los niveles en `APP_PRIORITIES`, este contador puede marcar 0) |

No hay sensor de «asignados a mí» a propósito: la API documentada no dice a
qué usuario pertenece una clave API personal, así que la integración no puede
contarlo de forma fiable sin adivinar.

## Evento de ticket nuevo

Cada ticket activo/pendiente realmente nuevo dispara:

```yaml
event_type: freescout_new_conversation
event_data:
  config_entry_id: <id de la entrada>
  conversation_id: 1234
  number: 56
  mailbox_id: 1
  mailbox_name: Support
  status: active
  priority: Urgent
  priority_id: 4
  count_in_cycle: 1
```

### Alerta de voz en el móvil (ejemplo)

Esta automatización habla en un móvil Android a través de la app de Home
Assistant y además deja una notificación normal. `mode: single` más la espera
corta agrupa varios tickets que entran a la vez en un solo aviso en lugar de
hablar una vez por ticket. Sustituye `notify.mobile_app_your_phone` por el
servicio de notificación de tu móvil y ajusta el enlace a tu instancia.

```yaml
automation:
  - alias: "FreeScout: alerta de voz de ticket nuevo"
    mode: single
    trigger:
      - platform: event
        event_type: freescout_new_conversation
    action:
      - action: notify.mobile_app_your_phone
        data:
          message: TTS
          data:
            ttl: 0
            priority: high
            media_stream: alarm_stream
            tts_text: >-
              {% if trigger.event.data.count_in_cycle > 1 %}
                Han entrado {{ trigger.event.data.count_in_cycle }} tickets
                nuevos en FreeScout
              {% else %}
                Ticket nuevo {{ trigger.event.data.priority }} en
                {{ trigger.event.data.mailbox_name }}
              {% endif %}
      - action: notify.mobile_app_your_phone
        data:
          title: "Ticket nuevo en FreeScout"
          message: >-
            Ticket #{{ trigger.event.data.number }} en
            {{ trigger.event.data.mailbox_name }}
            ({{ trigger.event.data.priority }})
          data:
            url: "https://support.example.org/conversation/{{ trigger.event.data.conversation_id }}"
      - delay: "00:00:10"
```

`media_stream: alarm_stream` hace que la alerta de voz suene aunque el volumen
multimedia esté bajo; usa `alarm_stream_max` para hablar al volumen máximo de
alarma y restaurarlo después. Por diseño, el texto hablado no contiene asunto
ni nombre del cliente, así que es seguro oírlo en público.

## Privacidad y seguridad

- Solo lectura: el cliente solo hace peticiones `GET`. Crear, asignar o cerrar
  tickets desde Home Assistant queda fuera de esta versión.
- Los asuntos, vistas previas, datos de cliente y contenido que devuelve la
  API se descartan al analizar la respuesta; nunca llegan a estados, atributos
  ni eventos.
- La consulta es saliente desde Home Assistant; no se expone ningún webhook
  entrante ni hay que abrir puertos.
- Antes de conectar una instancia laboral a un Home Assistant doméstico,
  comprueba que tu organización lo permite y valida primero contra una
  instancia de prueba.

## Limitaciones

- La latencia del aviso está limitada por el intervalo de consulta (hasta
  ~60 segundos por defecto). La entrega instantánea exigiría un webhook
  entrante, que esta integración evita a propósito.
- La detección mira los 100 tickets activos/pendientes más recientes por
  ciclo; más de 100 tickets nuevos con Home Assistant apagado no dispararían
  todos los eventos (los contadores sí reflejan la realidad).
- Las respuestas de clientes a tickets existentes aún no disparan eventos;
  solo los tickets nuevos.
- Aún sin validar contra una instancia real de FreeScout; está validada
  de extremo a extremo contra un simulador de la API documentada. Ver
  [docs/VALIDATION.md](docs/VALIDATION.md) para qué prueba eso, qué no,
  y el checklist con instancia real.

## Licencia

MIT. Ver [LICENSE](LICENSE).
