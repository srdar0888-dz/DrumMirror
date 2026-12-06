# -*- coding: utf-8 -*-
"""
DrumMirror - Parte 1: sacar los drums de una canción.

Qué hace:
  1. Separa la batería de la canción con IA (Demucs) en buena calidad.
  2. La separa en capas (kick, snare, hats, toms, platillos) con DrumSep.
  3. Corta cada golpe, descarta lo que no es batería y agrupa los repetidos.
  4. Quita las réplicas: si dos sonidos suenan igual, deja solo uno.
Resultado en  Resultados/<canción>/ :
  <canción> - Drums.wav      la batería completa
  Drums sueltos/<Tipo>/       cada sonido UNA sola vez (WAV 24 bits, pico -1 dB)
  resumen.txt                 qué salió y cuántas veces suena cada uno
"""
import os
import shutil
import sys
import time

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
# Instalado: el programa va en /Library/Application Support/DrumMirror/app y los datos de cada usuario
# en ~/Music/DrumMirror (canciones y resultados) y ~/Library/Application Support/DrumMirror (preferencias).
# En desarrollo (sin estas variables) todo queda en esta misma carpeta, como antes.
DATOS = os.environ.get("DRUMMIRROR_DATOS") or AQUI
CONFIG = os.environ.get("DRUMMIRROR_CONFIG") or AQUI
import nucleo  # noqa: E402
import espejo
import limpiar  # noqa: E402
import sonidos  # noqa: E402
import json


class _Tee:
    def __init__(self, *s):
        self.s = s

    def write(self, t):
        for x in self.s:
            try:
                x.write(t)
                x.flush()
            except Exception:
                pass

    def flush(self):
        pass


def armar_kit(destino, nivel="normal", log=print):
    """Arma 'Drums sueltos' con todos los sonidos distintos. nivel: menos / normal / mas."""
    trabajo = os.path.join(destino, "_motor")
    sueltos = os.path.join(destino, "Drums sueltos")
    if os.path.isfile(os.path.join(trabajo, "sesion.json")):
        finales, lineas, pat = sonidos.armar(trabajo, sueltos, sonidos.NIVELES.get(nivel, 0.80), log=log)
    else:  # resultados viejos sin sesión: solo el kit principal
        shutil.rmtree(sueltos, ignore_errors=True)
        finales, lineas = espejo.depurar(os.path.join(trabajo, "Kit"), sueltos, log=log)
        pat = None
    for f, ln in zip(finales, lineas):
        f["linea"] = ln
    escribir_midi(destino, pat, finales)
    return finales, pat


def escribir_midi(destino, pat, finales):
    """<canción> - Patrón <bpm> bpm.mid : cada sonido en su nota (C3 = el primero, como los pads)."""
    for f in os.listdir(destino):
        if f.endswith(".mid"):
            try:
                os.remove(os.path.join(destino, f))
            except OSError:
                pass
    if not pat or not pat["notas"]:
        return
    nota_de = {f["nombre"]: 36 + k for k, f in enumerate(finales)}
    gan = {f["nombre"]: f.get("ganancia", 1) for f in finales}
    ppq = 960
    notas = [dict(tick=max(0, int(round(n["pos"] * ppq))), nota=nota_de[n["s"]], vel=max(1, min(127, round(127 * gan[n["s"]] * (n["vel"] / 127) ** (1 / 0.6))))) for n in pat["notas"] if n["s"] in nota_de]
    nombre = f"{os.path.basename(destino)} - Patron {pat['bpm']:g} bpm.mid"
    nucleo.escribir_midi(os.path.join(destino, nombre), pat["bpm"], ppq, notas, fin=int(4 * ppq * pat["compases"]))
    pat["midi"] = nombre
    pat["notas_midi"] = {f["nombre"]: 36 + k for k, f in enumerate(finales)}


def guardar(destino, base, finales, segundos=None, nivel="normal", patron=None):
    p = os.path.join(destino, "resultado.json")
    viejo = {}
    if os.path.isfile(p):
        try:
            viejo = json.load(open(p, encoding="utf-8"))
        except Exception:
            pass
    drums = f"{base} - Drums.wav"
    datos = dict(cancion=base, fecha=viejo.get("fecha") if segundos is None else time.strftime("%Y-%m-%d %H:%M"),
                 segundos=viejo.get("segundos", 0) if segundos is None else segundos,
                 drums=drums, drums_ia="_motor/Stems/drums.wav", nivel=nivel, patron=patron,
                 sonidos=[dict(tipo=f["tipo"], nombre=f["nombre"],
                               archivo="Drums sueltos/" + f.get("carpeta", f["tipo"]).replace(os.sep, "/") + f"/{f['nombre']}.wav",
                               veces=f["veces"], juntados=f["juntados"], principal=f.get("principal", True),
                               ganancia=f.get("ganancia", 1), adelanto=f.get("adelanto", 0)) for f in finales])
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(datos, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(destino, "resumen.txt"), "w", encoding="utf-8") as fh:
        fh.write(f"DrumMirror - {base}\nProcesado: {datos['fecha']}  ({datos['segundos']} s)\n\n")
        fh.write(f"Batería completa: {drums}\n\nSonidos (cada uno una sola vez):\n")
        for f in finales:
            fh.write("  " + f["linea"] + "\n")
    return datos


def extraer(path, abrir=True):
    base = os.path.splitext(os.path.basename(path))[0]
    destino = os.path.join(DATOS, "Resultados", base)
    trabajo = os.path.join(destino, "_motor")
    t0 = time.time()
    nucleo.log(f"\n>>> {base}")
    nucleo.procesar(path, salida=trabajo)

    # 1) la batería completa, limpia de fugas (voz, bajo, sintes que la IA dejó pasar)
    drums = os.path.join(trabajo, "Stems", "drums.wav")
    final_drums = os.path.join(destino, f"{base} - Drums.wav")
    nucleo.log("[5/6] Limpiando la batería completa (quitando voces y sintes de fondo)...")
    try:
        d, sr = nucleo.leer_audio(drums)
        r, _ = nucleo.leer_audio(os.path.join(trabajo, "Stems", "no_drums.wav"))
        nucleo.escribir_wav(final_drums, limpiar.limpiar(d, r, sr), sr)
    except Exception as e:  # si algo falla, al menos la de la IA
        nucleo.log(f"      (no se pudo limpiar: {e}; dejo la de la IA)")
        shutil.copyfile(drums, final_drums)

    # 2) cada sonido distinto, una sola vez
    nucleo.log("[6/6] Juntando sonidos iguales y quitando réplicas...")
    finales, pat = armar_kit(destino, "normal", log=nucleo.log)
    guardar(destino, base, finales, segundos=round(time.time() - t0), nivel="normal", patron=pat)
    nucleo.log("\nListo:")
    for f in finales:
        nucleo.log("  " + f["linea"])
    nucleo.log(f"Carpeta: {destino}")
    if not abrir:
        return destino
    if sys.platform == "darwin":
        os.system(f'open "{destino}"')
    elif sys.platform.startswith("win"):
        os.startfile(destino)  # noqa
    return destino


def main():
    os.makedirs(CONFIG, exist_ok=True)
    logf = open(os.path.join(CONFIG, "log.txt"), "w", encoding="utf-8")
    sys.stdout = _Tee(sys.__stdout__, logf)
    sys.stderr = _Tee(sys.__stderr__, logf)
    archivos = [a for a in sys.argv[1:] if os.path.isfile(a)]
    if not archivos:
        nucleo.log("Elige la canción en la ventana que se abrió...")
        archivos = nucleo.elegir_archivos()
    if not archivos:
        nucleo.log("No elegiste ninguna canción.")
        return
    for f in archivos:
        try:
            extraer(f)
        except Exception:
            import traceback
            nucleo.log(f"ERROR con {f}:")
            traceback.print_exc()


if __name__ == "__main__":
    main()
