# Trayectorias de SatFleet

Calcula por dónde va a pasar cada cohete y lo guarda en un archivo por vuelo. Son simulaciones, no señal real del cohete.

**Para ver cómo va: abre [ESTADO.md](ESTADO.md).** Dice cuántos vuelos se cubren, cuáles faltan y cuánto se acierta. Lo escribe el robot.

## Qué hace solo, cada 2 horas

1. Mira en The Space Devs los lanzamientos de los próximos 4 meses (50 como mucho), también los que aún no tienen día.
2. Decide a qué órbita va cada uno.
3. Simula el vuelo y guarda el resultado en `trayectorias/`.
4. Dibuja la imagen que sale al compartir ese lanzamiento.
5. Una vez al día apunta a qué órbita fueron de verdad los vuelos ya hechos, y aprende de ellos.
6. Si hay algo que tú puedas arreglar, abre un aviso (Issue) y GitHub te manda un correo. Con los vuelos secretos no avisa.

## Cómo decide la órbita

Por este orden: `datos_a_mano.json`, lo que ponga Space Devs, reglas fijas (Starlink, estación espacial, heliosíncronas...), los vuelos anteriores (`historial.json`) y, por último, `constelaciones.json`. Para deducirla de los anteriores tienen que coincidir los dos últimos de la misma familia, o casi todos los de ese cohete desde esa base. Si no, no dibuja nada.

## Cómo simula cada cohete

| Cohete | Método | Etiqueta |
|---|---|---|
| Falcon 9 | Simulador propio, corregido con la altura y la velocidad medidas en más de 100 vuelos | `estimated` |
| Starship, New Glenn | Forma medida en vuelos reales | `estimated` |
| Electron, Soyuz, Atlas V 551 | Ficha ajustada a mano | `estimated` |
| 17 cohetes (Larga Marcha 2, 3B, 4, 6A, 7, Ariane 62, H3-22...) | Vuelos del DLR adaptados | `rough` |
| 37 cohetes de `cohetes.json` | Física de su ficha pública y subida de cohetes parecidos | `rough` |
| Cualquier otro | Ficha con proporciones normales | `rough` |

Si la dirección sale solo de la costumbre de ese cohete en esa base, la etiqueta es `rough` aunque el cohete sea bueno.

## Carpetas

| Carpeta o archivo | Qué es |
|---|---|
| `fichas/` | Cohetes ajustados a mano |
| `cohetes.json` | Fichas públicas del resto: peso, combustible y empuje |
| `constelaciones.json` | Constelaciones que van siempre a la misma órbita |
| `datos_a_mano.json` | Datos de un vuelo concreto que no están en ningún sitio |
| `plantillas/` | Vuelos ya conocidos (medidos y del DLR) |
| `simulador/` | El programa |
| `trayectorias/` | Los resultados, los que lee el Worker |
| `historial.json`, `precision.json`, `ESTADO.md`, `avisados.json` | Los escribe el robot |

## Uso a mano

En GitHub: pestaña **Actions** > **Trayectorias** > **Run workflow**.
En un ordenador: `pip install numpy scipy pillow` y `python simulador/generar.py`.
