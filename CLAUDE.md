# Instrucciones para Claude: portal Liga ABE (abexquisite)

Responde siempre en español.

Este repo genera un sitio estático privado. Solo `public/` se publica en Cloudflare Pages
(sin comando de build; directorio de salida `public`), detrás de Cloudflare Access.
Nunca pongas datos fuera de `public/` en lugares publicados ni quites la protección.

## Agregar partidos (lo que el usuario pide más seguido)
El usuario adjunta `data.json` de FIBA y dice la rama. Pide fecha y sede (vienen en la pantalla de FIBA del
partido); la hora y la jornada son opcionales: no las pidas.
1. Copia cada archivo a una carpeta temporal y verifícalo:
   `python3 -I tools/verify.py <rama> <archivos...>`
   - Si hay ERROR, no lo agregues: explícale al usuario qué falla.
   - Avisos (!) como equipo nuevo: pregunta nombre y abreviatura y agrégalo a `data/equipos.csv`.
   - Datos raros (entrenador que no corresponde, etc.): repórtalos, no los cambies sin permiso.
2. Guarda cada archivo válido como `data/<rama>/<id_fiba>.json`. El id viene en el nombre del
   archivo que sube el usuario (p. ej. `2902099data.json` → `2902099`). Si no lo trae, pregúntalo.
3. Agrega o actualiza la fila en `data/calendario.csv` (id,rama,jornada,fecha AAAA-MM-DD,hora HH:MM,sede).
4. `python3 -I tools/build.py` y revisa el sitio (que el partido aparezca, sin errores de consola).
5. Commit en `main` con mensaje en español (p. ej. "Jornada 3: 2 partidos varonil") y push.
6. Resume al usuario: partidos agregados, cambios en la tabla y cualquier problema.

## Plantillas
`data/plantillas/<CODIGO>.csv` (numero,nombres,apellido_paterno,apellido_materno,posicion,estatura_cm,
peso_kg,nacimiento,pais) y `data/plantillas/staff.csv`. El build cruza cada jugador de FIBA por número
y apellido; si no coinciden, avisa y no cambia el nombre. En la página solo se muestra la edad, no la
fecha de nacimiento.

## Fotos
`data/fotos/<CODIGO>/<numero>.jpg` (foto original). El build la recorta a la cara (256 px) en
`public/fotos/`. Si el usuario manda una foto, pregunta de qué número/equipo es si no lo dice.

## Qué se genera solo
`tools/build.py` arma todo desde los data.json: marcadores, tabla, líderes, equipos, página de
partido (resumen, box score, play-by-play, mapa de tiro) y página de cada jugador en cada partido
(estadísticas por cuarto, valoración por cuarto, jugadas, asistencias, mapa de tiro, temporada).
Rachas 🔥 (función `runs` en la plantilla): tramo de máx. 6 min de juego, 8+ pts, +6 de diferencia y rival ≤ la mitad.
Las estadísticas por cuarto salen de `tools/playerstats.py`; el build avisa ("aviso ...") si no
cuadran con el box score de FIBA. Si aparece un aviso, revísalo antes de publicar.

## Apartado de coaches (cifrado)
`tools/coachstats.py` calcula quintetos, rotación, con/sin jugador, momentos clave, tiempos muertos y
eficiencia. El build los cifra (AES-256-GCM, clave PBKDF2 de la contraseña en `data/secretos/coaches.txt`
con la sal de `coaches_salt.txt`) y la página los descifra en el navegador. Nunca escribas la contraseña
en `public/` ni en mensajes de commit. Para cambiarla: reemplaza `coaches.txt` (y la sal, para invalidar
los dispositivos recordados), build, push.

## Tablero de temporada de coaches (menú "Coaches")
`tools/season.py` arma el tablero de temporada del equipo propio (`OWN = 'AZT'` en build.py) con las
pestañas Equipo, Rotaciones, Pérdidas, Defensa, Cansancio, Fichas y Partidos (copia de la estructura de
la versión de coaches del sitio de scouting anterior). Va dentro del bloque cifrado. Las "lecturas" son
frases automáticas a partir de los números. Con pocos partidos los mínimos de minutos bajan a la mitad.

## Correcciones de diseño
Se editan en `tools/template.html` (la página) o `tools/build.py` (los datos). Después: build, revisar, commit, push.
