# Cómo instalar DrumMirror / How to install DrumMirror

## Español

### Requisitos
- Mac con chip **Apple** (M1, M2, M3, M4, M5…). Las Mac con Intel todavía no son compatibles.
- **macOS 11** o más nuevo.
- Unos **1,2 GB** libres.
- Un DAW con plugins **VST3** o **Audio Unit** (Ableton Live, FL Studio, Logic, etc.), o la app **DrumMirror** sola.

### 1. Descarga los dos instaladores
En la página de la versión ([Releases](../../releases)) baja:
1. **DrumMirror-1.0.pkg**: el plugin, la app y el motor.
2. **DrumMirror-Modelos-1.0.pkg**: los modelos de IA (van aparte; sin ellos no separa canciones nuevas).

### 2. Instala (primero DrumMirror, después Modelos)
1. **Cierra tu DAW.**
2. Doble clic en **DrumMirror-1.0.pkg**.
3. macOS va a decir que es de un **"desarrollador no identificado"**. Es normal: DrumMirror es gratis y todavía no está firmado por Apple. Para abrirlo:
   - **macOS 15 o más nuevo:** ve a **Configuración del Sistema → Privacidad y seguridad**, baja hasta el mensaje de DrumMirror y dale a **"Abrir igualmente"**.
   - **macOS 14 o anterior:** haz **clic derecho** sobre el archivo → **Abrir** → **Abrir**.
4. Lee y **acepta los términos de uso**, y pon la contraseña de tu Mac.
5. Repite con **DrumMirror-Modelos-1.0.pkg**.

### 3. Úsalo
- **Ableton Live:** abre Ableton. Si no aparece, ve a Configuración → Plug-ins, activa "Usar carpetas de plug-ins del sistema" (Audio Units y VST3) y **Volver a escanear**. Arrastra **DrumMirror** (en Plug-ins) a una pista MIDI.
- **FL Studio:** en el Plugin Manager dale a **Find plugins** y busca DrumMirror. Cárgalo como **instrumento** en el Channel Rack.
- **Sin DAW:** abre la app **DrumMirror** en Aplicaciones.
- La primera vez te pedirá aceptar los términos. Después: arrastra una canción a la ventana y espera. Al terminar, toca los pads, edita el MIDI y **arrastra** sonidos, MIDI o la batería a tu DAW.

### Dónde quedan tus archivos
- Tus canciones y resultados: **Música/DrumMirror**.
- Preferencias: `~/Library/Application Support/DrumMirror`.

### Desinstalar
Borra estas carpetas (pide la contraseña de tu Mac):
- `/Library/Audio/Plug-Ins/VST3/DrumMirror.vst3`
- `/Library/Audio/Plug-Ins/Components/DrumMirror.component`
- `/Applications/DrumMirror.app`
- `/Library/Application Support/DrumMirror`
- Y, si quieres, tus datos: `Música/DrumMirror` y `~/Library/Application Support/DrumMirror`.

### Problemas
- **"No se pudo abrir DrumMirror"**: reinstala DrumMirror-1.0.pkg y abre de nuevo la ventana del plugin.
- **"Faltan los modelos de IA"**: instala DrumMirror-Modelos-1.0.pkg.
- **Va lento o la Mac se calienta**: es normal mientras separa (usa mucho el procesador). Cierra otros programas. Una canción de 4 minutos tarda de 1 a 3 minutos en una Mac M1/M2.
- Contacto: srdar0888@gmail.com

---

## English

### Requirements
Apple Silicon Mac (M1 or newer), macOS 11+, ~1.2 GB free, a DAW with VST3 or Audio Unit support (or the standalone **DrumMirror** app).

### Install
1. Download **DrumMirror-1.0.pkg** and **DrumMirror-Modelos-1.0.pkg** from [Releases](../../releases).
2. Close your DAW. Open **DrumMirror-1.0.pkg** first, then **DrumMirror-Modelos-1.0.pkg**.
3. macOS will warn about an **unidentified developer** (DrumMirror is free and not yet signed by Apple):
   - **macOS 15+:** System Settings → Privacy & Security → **Open Anyway**.
   - **macOS 14 or earlier:** right-click the file → **Open** → **Open**.
4. Read and **accept the terms of use**, then enter your Mac password.

### Use
- **Ableton Live:** rescan plug-ins if needed (Settings → Plug-ins), then drag **DrumMirror** onto a MIDI track.
- **FL Studio:** Plugin Manager → Find plugins, then load DrumMirror as an instrument.
- **No DAW:** open the **DrumMirror** app in Applications.
- Drop a song into the window, wait, then play the pads, edit the MIDI and **drag** sounds, MIDI or drums into your DAW.

### Uninstall
Delete `/Library/Audio/Plug-Ins/VST3/DrumMirror.vst3`, `/Library/Audio/Plug-Ins/Components/DrumMirror.component`, `/Applications/DrumMirror.app` and `/Library/Application Support/DrumMirror` (plus, optionally, `~/Music/DrumMirror` and `~/Library/Application Support/DrumMirror`).

Contact: srdar0888@gmail.com
