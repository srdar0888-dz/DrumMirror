# -*- coding: utf-8 -*-
"""Se corre UNA vez (en una Mac con Ableton) para sacar el esqueleto de un Drum Rack.
Guarda _plantillas/drumrack.xml.gz: un Drum Rack vacio + un pad modelo con Simpler
(el Simpler por defecto de Ableton al soltar un sample en un pad). Sin samples de Ableton."""
import copy, gzip, os, sys
import xml.etree.ElementTree as ET

APP = sys.argv[1] if len(sys.argv) > 1 else "/Applications/Ableton Live 12 Intro.app"
CORE = os.path.join(APP, "Contents/App-Resources/Core Library")
RACK = os.path.join(CORE, "Racks/Drum Racks/Electronic/DS Drum Rack.adg")
SIMPLER = os.path.join(CORE, "Defaults/Dropping Samples/On Drum Rack/Sample on Drum Pad Default.adv")
PAD = sys.argv[2]  # un .adg de kit con Simpler en los pads (p. ej. un Factory Pack)
SALIDA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "_plantillas", "drumrack.xml.gz")

leer = lambda p: ET.fromstring(gzip.open(p).read())
rack, simpler, kit = leer(RACK), leer(SIMPLER), leer(PAD)

g = rack.find("GroupDevicePreset")
dg = g.find("Device/DrumGroupDevice")
dg.find("UserName").set("Value", "")
for e in list(g.find("BranchPresets")):
    g.find("BranchPresets").remove(e)
for ref in (g.find("PresetRef"), dg.find("LastPresetRef")):
    for c in list(ref):
        ref.remove(c)

pad = copy.deepcopy(kit.find(".//DrumBranchPreset"))
parte = copy.deepcopy(pad.find(".//OriginalSimpler").find(".//MultiSamplePart"))
nuevo = copy.deepcopy(simpler.find("OriginalSimpler"))
nuevo.set("Id", "0")  # dentro de <Device> Ableton exige Id en cada aparato
nuevo.find(".//MultiSampleMap/SampleParts").append(parte)
dev = pad.find("DevicePresets/AbletonDevicePreset/Device")
for c in list(dev):
    dev.remove(c)
dev.append(nuevo)
for t, v in (("Volume", "1"), ("Panorama", "0"), ("Detune", "0"), ("Name", "")):
    parte.find(t).set("Value", v)
sc = pad.find("SourceContext/BranchSourceContext/BrowserContentPath")
if sc is not None:
    sc.set("Value", "")

# limpiar referencias a archivos y packs de Ableton (rutas de otras computadoras, nombres de packs)
VACIAR = {"Path", "RelativePath", "LivePackName", "LivePackId", "BrowserContentPath", "OriginalFileSize", "OriginalCrc", "LastModDate"}
for doc in (rack, pad):
    for e in doc.iter():
        if e.tag in VACIAR and "Value" in e.attrib:
            e.set("Value", "0" if e.tag in ("OriginalFileSize", "OriginalCrc", "LastModDate") else "")

raiz = ET.Element("Plantilla")
raiz.append(rack)
raiz.append(pad)
os.makedirs(os.path.dirname(SALIDA), exist_ok=True)
with gzip.open(SALIDA, "wb") as fh:
    fh.write(ET.tostring(raiz, encoding="utf-8"))
print("listo:", SALIDA, os.path.getsize(SALIDA), "bytes")
