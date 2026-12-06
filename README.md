# DrumMirror

**Separa la batería de cualquier canción con IA, arma el kit y el patrón MIDI, y llévalos a tu DAW.**
*Extract the drums from any song with AI, build the kit and the MIDI pattern, and drag them into your DAW.*

Por / by **TheDZ** · Gratis / Free · macOS (Apple Silicon) · VST3 · Audio Unit · App

---

## Qué hace / What it does
- **Separa la batería** de una canción completa y la divide en capas: kick, snare, toms, hats y platillos.
- **Encuentra cada golpe** y arma un **kit de sonidos** (un sonido de cada uno, sin repetidos).
- **Saca el patrón MIDI** de la canción, que puedes editar: rejilla como en el piano roll de FL, zoom, selección y mover notas.
- Funciona como **instrumento** en Ableton Live, FL Studio y otros DAW. El MIDI toca el kit, con **salidas separadas** por familia.
- **Arrastra al DAW** los pads, el MIDI, la batería completa o solo la parte que seleccionas.
- **Exporta un Drum Rack** de Ableton con todo el kit.
- **Todo pasa en tu computadora:** tu audio no se sube a ningún lado.

## Descargar e instalar / Download and install
Ve a **[Releases](../../releases)** y sigue **[INSTALACION.md](INSTALACION.md)**.

Son dos instaladores:
- **DrumMirror** (el plugin y la app),
- **DrumMirror Modelos** (los modelos de IA, que van aparte).

## Importante / Important
- **Gratis y sin garantías.** Se usa **bajo tu propio riesgo**: usa mucho el procesador, y el autor no responde por daños al equipo, pérdida de datos ni problemas del DAW. Lee los **[Términos de uso](legal/TERMINOS_DE_USO.md)** ([English](legal/TERMS_OF_USE.md)).
- **Tú eres responsable del audio que procesas.** Si usas canciones de otras personas, necesitas su permiso para publicar o vender lo que saques.
- **Los modelos de IA no son de TheDZ.** Son de sus autores y se usan solo sin fines comerciales, con crédito:
  - **Demucs** (Alexandre Défossez / Meta),
  - **DrumSep** (aufr33 & jarredou).

  Ver **[Avisos de terceros](legal/AVISOS_DE_TERCEROS.md)**.
- **Privacidad:** [legal/PRIVACIDAD.md](legal/PRIVACIDAD.md).

## Código / Source code
Licencia **GNU AGPL v3** ([LICENSE](LICENSE)).

| Carpeta | Contenido |
|---|---|
| `app/` | El motor (Python + ONNX Runtime) y la interfaz (`ui.html`) |
| `plugin/` | El plugin VST3/AU y la app (C++ con [JUCE](https://juce.com), usado bajo AGPLv3) |
| `herramientas/` | Conversión de los modelos a ONNX y armado de los instaladores |

Los modelos **no** están en este repositorio. Se distribuyen aparte, en el instalador "DrumMirror Modelos".

## Contacto / Contact
srdar0888@gmail.com: dudas, problemas o pedidos de los titulares de derechos (se atienden de inmediato).

VST es una marca registrada de Steinberg Media Technologies GmbH. Audio Units es una marca de Apple Inc. Ableton y FL Studio son marcas de sus dueños. Su mención solo indica compatibilidad.
