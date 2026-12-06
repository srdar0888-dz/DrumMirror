#!/bin/bash
# Arma los dos instaladores de DrumMirror (macOS, Apple Silicon):
#   DrumMirror-1.0.pkg          -> plugin VST3 + AU, app independiente, motor y Python
#   DrumMirror-Modelos-1.0.pkg  -> los modelos de IA (aparte, por licencias)
# Uso: bash armar_instaladores.sh     (antes: compilar el plugin y tener _build/raiz/.../python listo)
set -euo pipefail
VER="1.0"
DK="$HOME/Music/drumkit"; B="$DK/_build"; SRC="$DK/DrumMirror ONNX"; PLG="$DK/DrumMirror Plugin/build/DrumMirror_artefacts/Release"
R="$B/raiz"; APP="$R/Library/Application Support/DrumMirror/app"; OUT="$B/salida"
rm -rf "$APP" "$R/Library/Audio" "$R/Applications" "$OUT" "$B/modelos_raiz" "$B/pkgs"
mkdir -p "$APP" "$R/Library/Audio/Plug-Ins/VST3" "$R/Library/Audio/Plug-Ins/Components" "$R/Applications" "$OUT" "$B/pkgs"

# 1) programa (sin canciones, resultados, respaldos ni datos personales)
for f in ui.html dm_servidor.py drummirror.py nucleo.py motor_onnx.py sonidos.py espejo.py limpiar.py drumrack.py LICENSE NOTICE.md; do cp "$SRC/$f" "$APP/"; done
cp -R "$SRC/_plantillas" "$APP/"
mkdir -p "$APP/legal" && cp -R "$SRC/legal/"* "$APP/legal/" && rm -f "$APP/legal/PENDIENTES_DEL_AUTOR.md"
# 2) plugin y app
cp -R "$PLG/VST3/DrumMirror.vst3" "$R/Library/Audio/Plug-Ins/VST3/"
cp -R "$PLG/AU/DrumMirror.component" "$R/Library/Audio/Plug-Ins/Components/"
cp -R "$PLG/Standalone/DrumMirror.app" "$R/Applications/"
# quitar scripts de Python que guardan rutas de esta computadora (tienen el nombre de usuario)
for f in "$R/Library/Application Support/DrumMirror/python/bin/"*; do head -c 2 "$f" | grep -q '#!' && rm -f "$f"; done  # scripts con rutas
find "$R" -name ".DS_Store" -delete; xattr -cr "$R"
# permisos: cualquier usuario puede leer y ejecutar (si no, el plugin no puede abrir el motor)
chmod -R a+rX "$R"; chmod -R go-w "$R"
# firma local (ad-hoc): obligatoria en Apple Silicon; no reemplaza la firma de Apple Developer
for b in "$R/Library/Audio/Plug-Ins/VST3/DrumMirror.vst3" "$R/Library/Audio/Plug-Ins/Components/DrumMirror.component" "$R/Applications/DrumMirror.app"; do codesign --force --deep -s - "$b"; done

# 3) script después de instalar: cerrar el motor viejo y refrescar la lista de Audio Units
mkdir -p "$B/scripts"
cat > "$B/scripts/postinstall" <<'SH'
#!/bin/bash
pkill -f "DrumMirror/app/dm_servidor.py" 2>/dev/null || true
killall -9 AudioComponentRegistrar 2>/dev/null || true
exit 0
SH
chmod +x "$B/scripts/postinstall"
pkgbuild --root "$R" --identifier com.thedz.drummirror --version "$VER" --install-location / --scripts "$B/scripts" "$B/pkgs/drummirror.pkg"

# 4) modelos (DrumSep va sin cambiar sus números: solo convertido de formato)
M="$B/modelos_raiz/Library/Application Support/DrumMirror/modelos"; mkdir -p "$M"
cp "$SRC/modelos/demucs_drums.onnx" "$M/"
cp "$SRC/modelos_originales_fp32/drumsep.onnx" "$M/"
cat > "$M/LEEME_MODELOS.txt" <<'TXT'
Modelos de IA usados por DrumMirror / AI models used by DrumMirror
- demucs_drums.onnx: Demucs v4 (htdemucs_ft, drums) - Alexandre Défossez / Meta. Convertido a ONNX.
- drumsep.onnx: DrumSep MDX23C - aufr33 & jarredou. Convertido a ONNX (mismos pesos).
Estos modelos NO son de TheDZ ni están bajo la licencia de DrumMirror. Solo uso no comercial y con crédito.
These models do NOT belong to TheDZ and are not covered by DrumMirror's license. Non-commercial use with credit only.
Ver / See: /Library/Application Support/DrumMirror/app/legal/AVISOS_DE_TERCEROS.md
TXT
xattr -cr "$B/modelos_raiz"; chmod -R a+rX "$B/modelos_raiz"; chmod -R go-w "$B/modelos_raiz"
pkgbuild --root "$B/modelos_raiz" --identifier com.thedz.drummirror.modelos --version "$VER" --install-location / "$B/pkgs/modelos.pkg"

# 5) instaladores finales con bienvenida y términos que hay que aceptar
for tipo in programa modelos; do
  if [ $tipo = programa ]; then pk=drummirror.pkg; id=com.thedz.drummirror; nom="DrumMirror $VER beta"; sal="DrumMirror-$VER-beta-Mac.pkg"; bien="$B/recursos/bienvenida.html"
  else pk=modelos.pkg; id=com.thedz.drummirror.modelos; nom="DrumMirror Modelos $VER"; sal="DrumMirror-Modelos-$VER-Mac.pkg"; bien="$B/recursos/bienvenida_modelos.html"; fi
  cat > "$B/dist_$tipo.xml" <<XML
<?xml version="1.0" encoding="utf-8"?>
<installer-gui-script minSpecVersion="2">
  <title>$nom</title>
  <welcome file="$(basename "$bien")" mime-type="text/html"/>
  <license file="terminos.txt" mime-type="text/plain"/>
  <options customize="never" require-scripts="false" hostArchitectures="arm64"/>
  <volume-check><allowed-os-versions><os-version min="11.0"/></allowed-os-versions></volume-check>
  <choices-outline><line choice="c"/></choices-outline>
  <choice id="c" visible="false"><pkg-ref id="$id"/></choice>
  <pkg-ref id="$id" version="$VER" onConclusion="none">$pk</pkg-ref>
</installer-gui-script>
XML
  productbuild --distribution "$B/dist_$tipo.xml" --resources "$B/recursos" --package-path "$B/pkgs" "$OUT/$sal"
done
ls -la "$OUT"
