# Arriendos en Cali

Casas y apartamentos en arriendo en Cali con 2 o más habitaciones, canon entre $1.200.000 y $2.000.000,
estrato 3 o más y fuera del oriente de la ciudad. Reúne Fincaraíz, Metrocuadrado, Ciencuadras, El País Clasificados, Punto Propiedad, Facebook Marketplace y webs de inmobiliarias de Cali, une los avisos
repetidos entre portales y los ordena dando más peso a lo publicado hace poco.

Página: https://sebasvivas.github.io/arriendos-cali/

## Cómo se actualiza

1. Poner un JSON por fuente en `datos/` (esquema en `ESQUEMA.md`).
2. `python3 construir.py` genera `index.html`.
3. Commit y push: GitHub Pages publica sola.

`oriente.json` lista los barrios que se excluyen. `notas.json` es el texto de "Lo que no está".

## Votos y marcas

Sebastián y Daniela votan me gusta o no me gusta, y cualquiera de los dos marca un inmueble como
"Pendiente respuesta" o "Ya no disponible". Todo se guarda en Supabase (proyecto `arriendos-cali`),
en dos tablas: `votos` (una fila por inmueble y persona) y `estados` (una fila por inmueble, compartida).
`supabase.json` tiene la URL y la clave publicable, que es pública por diseño; la clave secreta nunca va aquí.
Sin conexión, los cambios quedan en el teléfono y se envían al volver.
