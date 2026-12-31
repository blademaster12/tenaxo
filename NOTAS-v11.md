# v11 — Apagado ordenado de `serve`/`serve_state`

Qué hace: al recibir la **primera** señal (SIGINT o SIGTERM), el servidor deja de aceptar conexiones
(cierra el socket de escucha) y **drena** hasta 5 s (`K_SRV_DRAIN_MS 5000`): las respuestas ya medio
enviar terminan de salir, una petición a medias (cabecera con `Content-Length` sin el cuerpo) puede
terminar de llegar y se atiende con `Connection: close`, y las conexiones abiertas **sin bytes** se
cierran ya. Al quedar 0 conexiones o vencer el plazo, se cierra lo que quede y `serve`/`serve_state`
devuelve `Ok(peticiones atendidas)` como antes. Una **segunda** señal durante el drenaje sale al
instante (como antes). Sin señal, el comportamiento no cambia.

Cómo se usa: nada nuevo en el programa; es el mismo `serve(ctx, puerto, manejador)` y
`serve_state(ctx, puerto, inicial, manejador)`. Solo cambia el apagado: `SIGINT`/`SIGTERM` ahora
drenan 5 s en vez de cortar las conexiones de golpe.

Límites: el plazo del drenaje son 5 s (constante `K_SRV_DRAIN_MS` en el preámbulo C de `serve`); una
petición a medias que no se completa se corta al vencer el plazo (no se responde); la respuesta a una
petición completada durante el drenaje se envía con `Connection: close` como siempre; el estado de
`serve_state` que no se haya guardado se pierde igual (está en memoria).
