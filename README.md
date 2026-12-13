# abexquisite

Portal privado de estadísticas de la Liga ABE (estilo portal deportivo): marcadores, tabla, líderes, equipos y, por partido, resumen, box score, play-by-play y mapa de tiro.

- `data/<rama>/<id_fiba>.json`: un `data.json` de FIBA LiveStats por partido.
- `data/calendario.csv`: jornada y fecha de cada partido.
- `data/equipos.csv`: nombre y abreviatura que se muestran para cada equipo.
- `tools/verify.py`: revisa los archivos antes de agregarlos.
- `tools/build.py`: genera `public/index.html`.
- `public/`: lo único que se publica (Cloudflare Pages, protegido con Cloudflare Access).
