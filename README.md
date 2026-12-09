# Arriendos en Cali

Casas y apartamentos en arriendo en Cali con 2 o más habitaciones, canon entre $1.200.000 y $2.000.000,
estrato 3 o más y fuera del oriente de la ciudad. Reúne Fincaraíz, Metrocuadrado, Ciencuadras, El País Clasificados, Punto Propiedad, Facebook Marketplace y webs de inmobiliarias de Cali, une los avisos
repetidos entre portales y los ordena dando más peso a lo publicado hace poco.

Página: https://sebasvivas.github.io/arriendos-cali/

## Cómo se actualiza

La búsqueda de avisos nuevos corre sola en GitHub Actions (`.github/workflows/actualizar.yml`):

- Todos los días a las 6:07 a. m., hora de Colombia.
- Cuando alguien presiona "Buscar nuevos" en la página: queda un pedido en Supabase (tabla `pedidos`)
  y el trigger `pedidos_lanzar` lanza el proceso al instante; los nuevos llegan en unos 10 minutos.
  El trigger usa el secreto `github_token` de la bóveda (Vault) de Supabase: un token de GitHub de grano
  fino, solo para este repositorio y con permiso Actions de lectura y escritura. Vence cada año; al
  renovarlo, se cambia el valor del secreto. Si falta o venció, la revisión programada cada 10 minutos
  toma el pedido, aunque GitHub suele retrasarla.
- A mano, desde la pestaña Actions del repositorio ("Run workflow").

`actualizar.py` corre `recolectores/<portal>/nuevos.py` de cada portal: baja el listado fresco, abre solo
los avisos que no conoce y agrega al final de `datos/<portal>.json` los nuevos que cumplen los criterios,
con la fecha en que aparecieron (`descubierto`). Nunca borra ni cambia un aviso que ya estaba, así que los
votos y marcas no se tocan. Deja el resumen en `actualizacion.json` y la página lo muestra.
Facebook Marketplace y Renta Inmobiliaria no se automatizan: piden sesión iniciada o un navegador.

Desde el Mac: `python3 actualizar.py` (o `--solo fincaraiz,ciencuadras`). Las fichas descargadas quedan en
`.cache/`, que no se sube. `python3 recolectores/probar_acceso.py` dice qué portales responden.

Para cambiar la página a mano: `python3 construir.py` genera `index.html`; luego commit y push.

`oriente.json` lista los barrios que se excluyen. `notas.json` es el texto de "Lo que no está".

## Votos y marcas

Sebastián y Daniela votan me gusta o no me gusta, y cualquiera de los dos marca un inmueble como
"Pendiente respuesta" o "Ya no disponible". Todo se guarda en Supabase (proyecto `arriendos-cali`),
en tres tablas: `votos` (una fila por inmueble y persona), `estados` (una fila por inmueble, compartida)
y `pedidos` (cada búsqueda de nuevos: pedida, buscando, lista o con error; la maneja `pedidos.py`).
`supabase.json` tiene la URL y la clave publicable, que es pública por diseño; la clave secreta nunca va aquí.
Sin conexión, los cambios quedan en el teléfono y se envían al volver.
