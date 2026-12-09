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
