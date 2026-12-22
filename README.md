# Trayectorias de SatFleet

Calcula por dónde va a pasar cada cohete y lo guarda en un archivo por vuelo. Son simulaciones, no señal real del cohete.

## Qué hace solo, cada 4 horas

1. Mira en The Space Devs los lanzamientos de los próximos 14 días.
2. Para cada uno usa la ficha del cohete. Si no hay ficha, hace una aproximada.
3. Simula el vuelo y guarda el resultado en `trayectorias/`.
4. Dibuja la imagen que sale al compartir ese lanzamiento.
5. Si a un vuelo le falta algo, abre un aviso (Issue) y GitHub te manda un correo.

Si no sabe a qué órbita va, no dibuja nada.

## Carpetas

| Carpeta o archivo | Qué es |
|---|---|
| `fichas/` | Un archivo por cohete: peso, combustible y empuje |
| `datos_a_mano.json` | Datos de un vuelo concreto que no están en Space Devs, como la cronología oficial |
| `simulador/` | El programa |
| `trayectorias/` | Los resultados, los que leerá el Worker |

## Las dos etiquetas

- `estimated`: el cohete tiene su propia ficha.
- `rough`: ficha automática. En las pruebas la altura falló entre 4 y 17 km de media si se conocía la altura de la órbita. La posición falló entre 100 y 200 km.

## Uso a mano

En GitHub: pestaña **Actions** > **Trayectorias** > **Run workflow**.
En un ordenador: `pip install numpy scipy pillow` y `python simulador/generar.py`.
