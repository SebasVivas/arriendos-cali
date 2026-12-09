# Esquema común de salida (un archivo JSON por fuente: data/<fuente>.json)

Arreglo JSON de objetos. Un objeto por inmueble:

{
  "portal": "fincaraiz",                 // fuente
  "id": "123456",                        // id del aviso en el portal
  "url": "https://...",                  // enlace directo al aviso
  "titulo": "Apartamento en arriendo en Valle del Lili",
  "tipo": "apartamento",                 // apartamento | casa | apartaestudio | otro
  "canon": 1650000,                      // entero COP, arriendo mensual
  "administracion": 220000,              // entero COP o null si no se sabe
  "admin_incluida": false,               // true si el aviso dice que el canon incluye admin; null si no se sabe
  "habitaciones": 3,
  "banos": 2,                            // o null
  "area_m2": 68,                         // o null
  "parqueaderos": 1,                     // o null
  "estrato": 4,                          // o null
  "barrio": "Valle del Lili",            // o null
  "zona": "sur",                         // sur | norte | oeste | oriente | centro | null
  "direccion": null,
  "lat": 3.37, "lon": -76.52,            // o null
  "fecha_publicacion": "2026-12-01",     // YYYY-MM-DD; null si NO aparece. Nunca inventar.
  "fecha_actualizacion": "2026-12-05",   // YYYY-MM-DD o null
  "fecha_fuente": "created_at del JSON", // de dónde salió la fecha (o "relativa: hace 3 días" convertida)
  "fotos": ["https://...jpg", "..."],    // todas las fotos del aviso, en buena resolución (no thumbnails diminutos si hay mejor)
  "inmobiliaria": "Inmobiliaria X",      // o "particular" o null
  "telefono": null,                      // solo si aparece públicamente en el aviso
  "descripcion": "texto corto, máximo 400 caracteres"
}

Criterios de inclusión (filtrar ANTES de guardar):
- Municipio: Cali (no Jamundí, Yumbo, Palmira, Candelaria).
- Operación: arriendo (no venta, no arriendo por días/temporada/amoblado vacacional).
- Tipo: casa o apartamento (también apartaestudio si tiene 2+ habitaciones).
- Habitaciones >= 2.
- Canon entre 1.200.000 y 2.000.000 COP inclusive.
Las fechas relativas ("hace 3 días") se convierten con la fecha del día en que corre la descarga.
Nunca inventes datos: lo que no está, va null.
