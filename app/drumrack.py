# -*- coding: utf-8 -*-
"""NUEVO: arma un Drum Rack de Ableton (.adg) con los sonidos de una canción.

Cada sonido va en el pad de la misma nota que usa el MIDI de DrumMirror
(sonido 0 = C1 = nota 36, sonido 1 = C#1, ...), así el MIDI suena con su kit.
"""
import copy
import gzip
import json
import os
import xml.etree.ElementTree as ET

AQUI = os.path.dirname(os.path.abspath(__file__))
PLANTILLA = os.path.join(AQUI, "_plantillas", "drumrack.xml.gz")
# colores de Ableton (índice de la paleta) por tipo, parecidos a los de DrumMirror
COLOR = {"Kick": 14, "Snare": 0, "Clap": 21, "Hat": 12, "Tom": 3, "Cymbal": 20, "Perc": 15}


def _info_wav(path):
    try:
        import soundfile as sf
        i = sf.info(path)
        return int(i.frames), int(i.samplerate)
    except Exception:
        import wave
        with wave.open(path) as w:
            return w.getnframes(), w.getframerate()


def _poner_archivo(file_ref, path):
    vals = {"RelativePathType": "0", "RelativePath": "", "Path": path,
            "LivePackName": "", "LivePackId": "", "OriginalFileSize": str(os.path.getsize(path)),
            "OriginalCrc": "0"}
    for c in file_ref:
        if c.tag in vals:
            c.set("Value", vals[c.tag])


def crear(destino, salida=None):
    """destino: carpeta del resultado (con resultado.json). Devuelve la ruta del .adg."""
    with open(os.path.join(destino, "resultado.json"), encoding="utf-8") as fh:
        res = json.load(fh)
    raiz = ET.fromstring(gzip.open(PLANTILLA).read())
    doc, modelo = raiz[0], raiz[1]
    g = doc.find("GroupDevicePreset")
    g.find("Device/DrumGroupDevice/UserName").set("Value", f"{res['cancion']} - DrumMirror")
    ramas = g.find("BranchPresets")
    for k, s in enumerate(res["sonidos"]):
        nota = 36 + k
        if nota > 127:
            break
        wav = os.path.realpath(os.path.join(destino, s["archivo"]))
        if not os.path.isfile(wav):
            continue
        frames, sr = _info_wav(wav)
        p = copy.deepcopy(modelo)
        p.set("Id", str(k))
        p.find("Name").set("Value", s["nombre"])
        p.find("ZoneSettings/ReceivingNote").set("Value", str(128 - nota))  # así lo guarda Ableton
        p.find("ZoneSettings/ChokeGroup").set("Value", "0")
        p.find("DocumentColorIndex").set("Value", str(COLOR.get(s.get("tipo"), 15)))
        p.find("AutoColored").set("Value", "false")
        parte = p.find(".//MultiSamplePart")
        parte.find("Name").set("Value", s["nombre"])
        ganancia = s.get("ganancia")
        if ganancia:
            parte.find("Volume").set("Value", f"{min(1.0, float(ganancia)):.4f}")
        fin = str(max(0, frames - 1))
        parte.find("SampleStart").set("Value", "0")
        parte.find("SampleEnd").set("Value", fin)
        for lazo in ("SustainLoop", "ReleaseLoop"):
            parte.find(f"{lazo}/Start").set("Value", "0")
            parte.find(f"{lazo}/End").set("Value", fin)
        ref = parte.find("SampleRef")
        _poner_archivo(ref.find("FileRef"), wav)
        for fr in ref.iter("FileRef"):
            _poner_archivo(fr, wav)
        bcp = ref.find(".//BrowserContentPath")
        if bcp is not None:
            bcp.set("Value", "")
        ref.find("LastModDate").set("Value", str(int(os.path.getmtime(wav))))
        ref.find("DefaultDuration").set("Value", str(frames))
        ref.find("DefaultSampleRate").set("Value", str(sr))
        ramas.append(p)
    salida = salida or os.path.join(destino, f"{res['cancion']} - DrumMirror.adg")
    xml = b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(doc, encoding="unicode").encode("utf-8")
    with gzip.open(salida, "wb") as fh:
        fh.write(xml)
    return salida


if __name__ == "__main__":
    import sys
    print(crear(sys.argv[1]))
