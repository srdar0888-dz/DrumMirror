# -*- coding: utf-8 -*-
"""
DrumMirror - nucleo (motor de separacion y deteccion, heredado de la mejor version)
Saca los drums de una cancion con IA (Demucs), detecta cada golpe,
lo clasifica y arma un kit de one-shots en WAV para FL Studio.

Uso:  python ovni_motor.py cancion.mp3 [--rapido] [--sensibilidad 1.0]
"""
import argparse
import os as _os
try:  # Mac con Python de python.org: certificados para bajar los modelos
    import certifi as _certifi
    _os.environ.setdefault('SSL_CERT_FILE', _certifi.where())
except ImportError:
    pass
os_env = __import__('os').environ
os_env.setdefault('HF_HUB_DISABLE_SYMLINKS_WARNING', '1')
import json
import os
import sys
import time

import numpy as np
from scipy.signal import find_peaks
from scipy.ndimage import median_filter

try:
    import soundfile as sf
except ImportError:  # solo para pruebas sin soundfile
    sf = None

CLASES = ["Kick", "Snare", "Clap", "Hat", "Tom", "Perc", "Cymbal"]


def log(msg):
    print(msg, flush=True)


# NUEVO: avance de las dos IAs, para que la ventana calcule cuánto falta
PROGRESO = {}


def _avance(etapa):
    PROGRESO.update(etapa=etapa, hecho=0, total=0, desde=time.time(), t1=None)

    def avance(h, t):
        if h == 1:  # el primer pedazo tarda más (la IA se está preparando): medir desde aquí
            PROGRESO["t1"] = time.time()
        PROGRESO.update(hecho=h, total=t)
    return avance


# ----------------------------------------------------------------- audio I/O
def leer_audio(path):
    data, sr = sf.read(path, always_2d=True, dtype="float32")
    return data, sr  # (n, canales)


def escribir_wav(path, data, sr):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if sf is not None:
        sf.write(path, data, sr, subtype="PCM_24")
    else:
        from scipy.io import wavfile
        wavfile.write(path, sr, (np.clip(data, -1, 1) * 32767).astype(np.int16))


# ------------------------------------------------------------ separacion IA
def _a_44k_estereo(data, sr):
    """(n, canales) -> (2, n) a 44100 Hz, como demucs.audio.convert_audio."""
    x = data.T
    if x.shape[0] == 1:
        x = np.repeat(x, 2, 0)
    elif x.shape[0] > 2:
        x = x[:2]
    if sr != 44100:
        from math import gcd
        from scipy.signal import resample_poly
        g = gcd(int(sr), 44100)
        x = resample_poly(x, 44100 // g, int(sr) // g, axis=1)
    return np.ascontiguousarray(x, dtype=np.float32), 44100


def separar_drums(path, rapido=False):
    """IA 1 (Demucs htdemucs_ft, especialista de drums) corriendo en ONNX, sin PyTorch."""
    import motor_onnx
    log("[1/4] Cargando modelo de IA 'htdemucs_ft' (drums, ONNX)...")
    motor_onnx.sesion("demucs_drums.onnx")
    data, sr = leer_audio(path)
    wav, sr = _a_44k_estereo(data, sr)
    ref = wav.mean(0)
    mu, sd = ref.mean(), ref.std() + 1e-8
    x = (wav - mu) / sd
    log("[2/4] Separando la bateria (esto es lo que mas tarda)...")
    t0 = time.time()
    PROGRESO.clear()
    PROGRESO["minutos"] = wav.shape[-1] / 44100 / 60
    PROGRESO["tiempos"] = {}
    drums = motor_onnx.demucs_drums(x, shifts=1, progreso=_avance("demucs")) * sd + mu
    PROGRESO["tiempos"]["demucs"] = time.time() - t0
    log(f"      listo en {time.time() - t0:.0f} s")
    return drums.T.astype(np.float32), wav.T.astype(np.float32), sr


CAPAS = {"kick": "Kick", "snare": "Snare", "toms": "Tom", "hh": "Hat",
         "ride": "Cymbal", "crash": "Cymbal"}


def separar_capas(drums, sr):
    """IA 2 (DrumSep): separa la bateria capa por capa
    en kick, snare, toms, hh, ride y crash. Corre en ONNX."""
    import motor_onnx
    log("      Separando capa por capa: kick / snare / toms / hats / platillos...")
    t0 = time.time()
    if sr != 44100:
        d, _ = _a_44k_estereo(drums, sr)
        drums_44 = d.T
    else:
        drums_44 = drums
    stems = motor_onnx.drumsep(drums_44, progreso=_avance("drumsep"))
    out = {k: np.asarray(v, dtype=np.float32)[: len(drums)] for k, v in stems.items()}
    PROGRESO.setdefault("tiempos", {})["drumsep"] = time.time() - t0
    PROGRESO.update(etapa="resto", desde=time.time())
    log(f"      listo en {time.time() - t0:.0f} s")
    return out



# filtro de graves por capa: quita el 808 / kick que se cuela en otras capas
HP_CAPA = {"hh": 250, "ride": 300, "crash": 300, "snare": 90, "toms": 55}
# largo minimo (ms) para que sea un golpe real y no un pedacito de otra cosa
MIN_MS = {"Cymbal": 80, "Snare": 40, "Clap": 40, "Hat": 15, "Tom": 50, "Kick": 40, "Perc": 20}


def pasa_altos(x, sr, fc):
    from scipy.signal import butter, sosfilt
    return sosfilt(butter(2, fc, "high", fs=sr, output="sos"), x, axis=0).astype(np.float32)


def es_golpe(seg, sr, clase):
    """Descarta lo que no es bateria: pedacitos, ataques lentos (pads, risers)."""
    if len(seg) < MIN_MS.get(clase, 20) / 1000 * sr:
        return False
    if clase != "Kick":
        m = seg.mean(axis=1)
        w = max(1, int(0.005 * sr))
        env = np.sqrt(np.convolve(m ** 2, np.ones(w) / w, mode="same"))
        if np.argmax(env) > 0.015 * sr:  # tarda en llegar al maximo: no es un golpe
            return False
    if clase in ("Snare", "Clap", "Hat", "Cymbal"):
        # si casi toda su energia esta por debajo de 150 Hz, es un kick/808 colado
        m = seg.mean(axis=1)[: int(0.08 * sr)]
        P = np.abs(np.fft.rfft(m * np.hanning(len(m)), 8192)) ** 2
        f = np.fft.rfftfreq(8192, 1 / sr)
        if P[f < 150].sum() > 0.6 * P.sum():
            return False
    return True


def golpes_de_capa(capa, sr, sensibilidad, clase_fija=None, hp=None):
    original = capa
    if hp:
        capa = pasa_altos(capa, sr, hp)
    inicios = detectar_golpes(capa.mean(axis=1), sr, sensibilidad)
    items = []
    # en el kick no se busca "otro golpe" dentro del corte: el 808 crece y se confundia
    for a, seg, pre in cortar(capa, sr, inicios, reataque=(clase_fija != "Kick")):
        r = rasgos(seg, sr, pre)
        r["suciedad"] = float(np.sqrt(np.mean(pre ** 2)) / (r["pico"] + 1e-9)) if len(pre) else 0.0
        clase = clase_fija or clasificar(r)
        if clase_fija and not es_golpe(seg, sr, clase):
            continue
        if hp and clase == "Tom":
            # si al quitar los graves casi no queda nada, era un 808 / bajo, no un tom
            bruto = original[a:a + len(seg)]
            if np.mean(seg ** 2) < 0.2 * np.mean(bruto ** 2):
                continue
            # cola afinada por debajo de 70 Hz = nota de 808 / bajo, no un tom
            cola = seg[int(0.05 * sr):].mean(axis=1)
            if len(cola) > 2048:
                P = np.abs(np.fft.rfft(cola * np.hanning(len(cola)))) ** 2
                f = np.fft.rfftfreq(len(cola), 1 / sr)
                m = (f > 25) & (f < 8000)
                if f[m][np.argmax(P[m])] < 70 and np.sum(P[(f > 25) & (f < 70)]) > 0.5 * np.sum(P[m]):
                    continue
        items.append(dict(inicio=a, seg=seg, r=r, clase=clase))
    if clase_fija and items:
        # quitar el "eco" de otros instrumentos que se colo en esta capa
        ref = np.percentile([i["r"]["pico"] for i in items], 90)
        items = [i for i in items if i["r"]["pico"] >= 0.15 * ref]
    return items


# ------------------------------------------------------- deteccion de golpes
def stft_mag(y, n_fft=2048, hop=256):
    pad = n_fft // 2
    y = np.pad(y, (pad, pad))
    n = 1 + (len(y) - n_fft) // hop
    idx = np.arange(n_fft)[None, :] + hop * np.arange(n)[:, None]
    frames = y[idx] * np.hanning(n_fft)[None, :]
    return np.abs(np.fft.rfft(frames, axis=1))  # (frames, bins)


def detectar_golpes(mono, sr, sensibilidad=1.0):
    hop = 256
    S = stft_mag(mono, hop=hop)
    L = np.log1p(10 * S)
    d = np.maximum(L[1:] - L[:-1], 0)
    d = np.vstack([L[:1], d])
    f = np.fft.rfftfreq(2048, 1 / sr)
    # flujo por bandas (graves / medios / agudos) para no perder el kick
    # debajo de la cola de un snare, ni un hat encima de un 808
    flux = np.zeros(len(d))
    for lo, hi in [(20, 200), (200, 2500), (2500, 20000)]:
        b = d[:, (f >= lo) & (f < hi)].sum(axis=1)
        flux = np.maximum(flux, b / (np.percentile(b, 99.5) + 1e-9))
    flux = np.concatenate([[0], flux])  # para poder detectar un golpe en t=0
    # umbral adaptativo
    base = median_filter(flux, size=int(0.5 * sr / hop) | 1)
    umbral = base + 0.25 / max(sensibilidad, 0.05)
    picos, _ = find_peaks(flux, height=umbral, distance=max(1, int(0.045 * sr / hop)))
    picos = picos - 1

    env = np.abs(mono)
    golpes = []
    for p in picos:
        c = max(p, 0) * hop
        a, b = max(0, c - int(0.03 * sr)), min(len(mono), c + int(0.03 * sr))
        if b <= a:
            continue
        pk = a + int(np.argmax(env[a:b]))
        pico = env[pk]
        if pico < 10 ** (-45 / 20):
            continue
        # buscar hacia atras donde empieza el golpe (10% del pico)
        ini = pk
        lim = max(0, pk - int(0.025 * sr))
        while ini > lim and env[ini] > 0.1 * pico:
            ini -= 1
        golpes.append(max(0, ini - int(0.001 * sr)))
    golpes = sorted(set(golpes))
    # quitar duplicados muy pegados
    final = []
    for g in golpes:
        if not final or g - final[-1] > int(0.03 * sr):
            final.append(g)
    return final


def cortar(drums, sr, inicios, max_seg=1.2, reataque=True):
    mono = drums.mean(axis=1)
    cortes = []
    w = max(1, int(0.005 * sr))
    for i, a in enumerate(inicios):
        b = inicios[i + 1] - int(0.008 * sr) if i + 1 < len(inicios) else len(mono)
        b = min(b, a + int(max_seg * sr))
        seg = drums[a:b].copy()
        if len(seg) < int(0.02 * sr):
            continue
        envs = np.sqrt(np.convolve(seg.mean(axis=1) ** 2, np.ones(w) / w, mode="same"))
        pico = envs.max() + 1e-12
        # golpe falso: lo fuerte llega despues (era un ruidito antes del golpe real)
        ini = envs[: int(0.04 * sr)].max()
        if np.argmax(envs) > int(0.04 * sr) and pico > 2 * ini:
            continue
        # si dentro del corte arranca otro golpe, cortar justo antes
        w2 = int(0.02 * sr)  # ventana larga: no confundir ciclos de un 808 con otro golpe
        env2 = np.sqrt(np.convolve(seg.mean(axis=1) ** 2, np.ones(w2) / w2, mode="same"))
        pk = int(np.argmax(env2))
        minimo, imin = env2[pk], pk
        for j in (range(pk + 1, len(env2), 32) if reataque else []):
            if env2[j] < minimo:
                minimo, imin = env2[j], j
            elif j - pk > int(0.03 * sr) and env2[j] > 3 * minimo and env2[j] > 0.05 * env2[pk]:
                corte = max(imin - w2 // 2, int(0.03 * sr))
                envs = envs[:corte]
                seg = seg[:corte]
                break
        if len(seg) < int(0.02 * sr):
            continue
        # recortar la cola cuando ya bajo 40 dB
        vivos = np.where(envs > pico * 10 ** (-40 / 20))[0]
        fin = vivos[-1] + 1 if len(vivos) else len(seg)
        seg = seg[:max(fin, int(0.03 * sr))]
        # fades (mas largo si el golpe quedo cortado todavia sonando: evita el "click")
        cola = np.sqrt(np.mean(seg[-int(0.02 * sr):].mean(axis=1) ** 2)) if len(seg) > int(0.04 * sr) else 0
        fo_ms = 0.04 if cola > 0.1 * (np.abs(seg).max() + 1e-9) else 0.015
        fi, fo = int(0.001 * sr), min(int(fo_ms * sr), len(seg) // 4)
        seg[:fi] *= np.linspace(0, 1, fi)[:, None]
        seg[-fo:] *= np.linspace(1, 0, fo)[:, None]
        pre = drums[max(0, a - int(0.04 * sr)):a].mean(axis=1)
        cortes.append((a, seg, pre))
    return cortes


# --------------------------------------------------------- clasificacion
BANDAS = [(20, 120), (120, 300), (300, 1500), (1500, 6000), (6000, 20000)]
EDGES = np.geomspace(30, 16000, 25)


def _psd(x, nfft):
    w = np.hanning(len(x))
    return np.abs(np.fft.rfft(x * w, nfft)) ** 2 / (np.sum(w ** 2) + 1e-12)


def rasgos(seg, sr, pre=None):
    m = seg.mean(axis=1)
    n = min(len(m), int(0.15 * sr))
    nfft = 1 << int(np.ceil(np.log2(max(n, 2048))))
    P = _psd(m[:n], nfft)
    if pre is not None and len(pre) > int(0.01 * sr):
        # restar la cola del golpe anterior que sigue sonando
        P = np.maximum(P - _psd(pre, nfft), 0)
    f = np.fft.rfftfreq(nfft, 1 / sr)
    tot = P.sum() + 1e-12
    bandas = [P[(f >= lo) & (f < hi)].sum() / tot for lo, hi in BANDAS]
    centroide = float((f * P).sum() / tot)
    acum = np.cumsum(P) / tot
    corte_alto = float(f[min(np.searchsorted(acum, 0.95), len(f) - 1)])  # 95% de la energia
    corte_bajo = float(f[min(np.searchsorted(acum, 0.05), len(f) - 1)])  # 5% de la energia
    planitud = float(np.exp(np.mean(np.log(P + 1e-12))) / (np.mean(P) + 1e-12))

    w = max(1, int(0.004 * sr))
    env = np.sqrt(np.convolve(m ** 2, np.ones(w) / w, mode="same"))
    pk = int(np.argmax(env))
    bajo = np.where(env[pk:] < env[pk] * 0.1)[0]
    decay = float((bajo[0] if len(bajo) else len(env) - pk) / sr)

    # rafagas en los primeros 40 ms (los claps tienen varias)
    ini = env[: int(0.045 * sr)]
    p, _ = find_peaks(ini, height=ini.max() * 0.4, prominence=ini.max() * 0.25, distance=int(0.007 * sr))
    rafagas = len(p)

    # huella para agrupar golpes iguales
    perfil = np.array([P[(f >= EDGES[i]) & (f < EDGES[i + 1])].sum() for i in range(len(EDGES) - 1)])
    perfil = 10 * np.log10(perfil / tot + 1e-9)
    perfil_db = perfil.copy()
    vivas = np.where(perfil > perfil.max() - 24)[0]  # bandas con energia real
    borde_bajo, borde_alto = int(vivas[0]), int(vivas[-1])
    perfil = (perfil - perfil.mean()) / (perfil.std() + 1e-9)
    huella = np.concatenate([perfil, [np.log(decay + 1e-3) * 2]])

    # huella del ataque (primeros 40 ms): para el kick, que suele llevar
    # notas de 808 distintas detras pero es el mismo golpe
    n2 = min(len(m), int(0.04 * sr))
    P2 = _psd(m[:n2], nfft)
    f2 = np.fft.rfftfreq(nfft, 1 / sr)
    pc = np.array([P2[(f2 >= EDGES[i]) & (f2 < EDGES[i + 1])].sum() for i in range(len(EDGES) - 1)])
    pc = 10 * np.log10(pc / (P2.sum() + 1e-12) + 1e-9)
    huella_corta = (pc - pc.mean()) / (pc.std() + 1e-9)

    # como termina: si el corte acaba todavia fuerte, el golpe quedo cortado
    cola_f = np.sqrt(np.mean(m[-int(0.02 * sr):] ** 2)) if len(m) > int(0.04 * sr) else 0.0
    final_db = float(20 * np.log10(cola_f / (np.abs(m).max() + 1e-9) + 1e-9))

    return dict(final_db=final_db, huella_corta=huella_corta, bandas=bandas, centroide=centroide, corte_alto=corte_alto, corte_bajo=corte_bajo, perfil_db=perfil_db, borde_bajo=borde_bajo, borde_alto=borde_alto, planitud=planitud,
                decay=decay, rafagas=rafagas, huella=huella,
                pico=float(np.abs(seg).max()))


def clasificar(r):
    sub, low, mid, hm, hi = r["bandas"]
    if sub + low > 0.55 and hi < 0.1:
        return "Kick" if sub >= 0.3 else "Tom"
    if hi > 0.45 and sub + low < 0.15:
        return "Hat" if r["decay"] < 0.25 else "Cymbal"
    if mid + hm > 0.45:
        if r["rafagas"] >= 2 or low < 0.06:
            return "Clap"
        return "Snare"
    if sub + low > 0.45:
        return "Tom"
    return "Perc"


# banda "ajena" por tipo: energia que NO deberia tener (golpes encimados)
_AJENA = {"Kick": [3, 4], "Tom": [3, 4], "Hat": [0, 1], "Cymbal": [0, 1],
          "Snare": [0], "Clap": [0], "Perc": []}


def ordenar_por_calidad(g, clase):
    """De un grupo de golpes iguales, el mas limpio y tipico:
    sin cola del golpe anterior, sin otro golpe encima y parecido al resto."""
    pmax = max(i["r"]["pico"] for i in g)
    cands = [i for i in g if i["r"]["pico"] >= 0.5 * pmax] or g
    centro = np.mean([i["r"]["huella"] for i in g], axis=0)
    lens = np.array([len(i["seg"]) for i in g])
    lmed = np.percentile(lens, 75)  # preferir los golpes completos, no los mas cortos

    def costo(i):
        dist = np.linalg.norm(i["r"]["huella"] - centro) / np.sqrt(len(centro))
        sucio = min(i["r"].get("suciedad", 0), 1)
        ajena = sum(i["r"]["bandas"][k] for k in _AJENA.get(clase, []))
        largo = abs(len(i["seg"]) - lmed) / (lmed + 1)
        otros = min(i["r"].get("otros", 0), 1)
        solo = -0.5 if "seg_original" in i else 0
        cortado = max(0.0, (i["r"].get("final_db", -60) + 30) / 10)  # 0 si termina bajito
        return dist + 2 * sucio + 3 * ajena + 0.5 * largo + 2 * otros + solo + 2 * cortado
    ids = {id(i) for i in cands}
    return sorted(cands, key=costo) + sorted([i for i in g if id(i) not in ids], key=costo)


def elegir_mejor(g, clase):
    return ordenar_por_calidad(g, clase)[0]


def agrupar(items, umbral=2.0, clave="huella"):
    grupos = []  # cada grupo: lista de items
    for it in sorted(items, key=lambda z: -z["r"]["pico"]):
        mejor, dmin = None, 1e9
        for g in grupos:
            d = np.linalg.norm(it["r"][clave] - g[0]["r"][clave]) / np.sqrt(len(it["r"][clave]))
            if d < dmin:
                mejor, dmin = g, d
        if mejor is not None and dmin < umbral * 0.5:
            mejor.append(it)
        else:
            grupos.append([it])
    return sorted(grupos, key=lambda g: -len(g))


def _espectro_ataque(it, sr):
    m = it["seg"].mean(axis=1)[: int(0.06 * sr)]
    P = np.abs(np.fft.rfft(m * np.hanning(len(m)), 4096)) ** 2
    f = np.fft.rfftfreq(4096, 1 / sr)
    E = np.geomspace(30, 16000, 25)
    p = np.array([P[(f >= E[k]) & (f < E[k + 1])].sum() for k in range(24)])
    return p / (np.linalg.norm(p) + 1e-12)


def quitar_ecos_entre_capas(items, sr):
    """Un mismo golpe a veces aparece en dos capas (ej: el snare tambien en la de toms).
    Si dos capas tienen un golpe casi al mismo tiempo, con el mismo color de sonido,
    el mas debil es eco del otro y se quita. Si suenan distinto (kick + timbal), se quedan los dos."""
    items = sorted(items, key=lambda i: i["inicio"])
    quitar = set()
    for k, a in enumerate(items):
        for b in items[k + 1:]:
            if b["inicio"] - a["inicio"] > 0.025 * sr:
                break
            if a.get("capa") == b.get("capa"):
                continue
            fuerte, debil = (a, b) if a["r"]["pico"] >= b["r"]["pico"] else (b, a)
            if debil["r"]["pico"] < 0.7 * fuerte["r"]["pico"]:
                if float(_espectro_ataque(fuerte, sr) @ _espectro_ataque(debil, sr)) >= 0.5:
                    quitar.add(id(debil))
    return [i for i in items if id(i) not in quitar]


def escribir_midi(path, bpm, ppq, notas, largo=None, fin=None):
    """MIDI tipo 0: una nota por golpe (pad 1 = C3/36 en FL)."""
    import struct
    largo = largo or int(ppq) // 4  # semicorchea
    ev = []
    for n in notas:
        t, nota = int(n["tick"]), int(n["nota"]) & 127
        vel = max(1, min(127, int(n.get("vel", 100))))
        ev.append((t, 1, bytes([0x90, nota, vel])))
        ev.append((t + largo, 0, bytes([0x80, nota, 0])))
    ev.sort(key=lambda e: (e[0], e[1]))

    def vlq(v):
        out = [v & 0x7F]
        v >>= 7
        while v:
            out.append((v & 0x7F) | 0x80)
            v >>= 7
        return bytes(reversed(out))

    mpqn = int(round(60_000_000 / float(bpm)))
    trk = bytearray(b"\x00\xff\x51\x03" + mpqn.to_bytes(3, "big"))
    trk += b"\x00\xff\x58\x04\x04\x02\x18\x08"  # 4/4
    ultimo = 0
    for t, _, data in ev:
        trk += vlq(t - ultimo) + data
        ultimo = t
    trk += vlq(max(0, (fin or ultimo) - ultimo)) + b"\xff\x2f\x00"
    with open(path, "wb") as fh:
        fh.write(b"MThd" + struct.pack(">IHHH", 6, 0, 1, int(ppq)))
        fh.write(b"MTrk" + struct.pack(">I", len(trk)) + bytes(trk))


def detectar_bpm(marcas):
    """Tempo por coherencia de fase: los golpes caen en una rejilla de semicorcheas
    y el kick marca el pulso."""
    ts = np.array([m[0] for m in marcas])
    kick = np.array([m[0] for m in marcas if m[1] == "Kick"])

    def vs(a, P):
        if len(a) == 0:
            return 0.0
        ang = 2 * np.pi * a / P
        return float(np.hypot(np.cos(ang).sum(), np.sin(ang).sum()) / len(a))
    mejor, bpm = -1, 100.0
    for b in np.arange(75, 160.001, 0.25):
        P = 60 / b
        sc = vs(ts, P / 4) * 0.5 + (vs(kick, P) if len(kick) > 8 else vs(ts, P)) * 0.5
        if sc > mejor:
            mejor, bpm = sc, b
    return round(bpm * 2) / 2


def fase_rejilla(marcas, bpm):
    P = 60 / bpm / 4
    ang = 2 * np.pi * np.array([m[0] for m in marcas]) / P
    ph = np.arctan2(np.sin(ang).sum(), np.cos(ang).sum()) % (2 * np.pi)
    return P, ph / (2 * np.pi) * P


def elegir_loop(eventos, bpm, t0, compases=1):
    """Busca el pedazo de N compases que mejor representa el beat:
    el que tiene mas instrumentos distintos y cuyo patron mas se repite.
    eventos: [(t, pad, vel)]. Devuelve (inicio_seg, largo_seg)."""
    P = 60 / bpm / 4
    largo = 16 * P * compases
    if not eventos:
        return 0.0, largo
    pasos = [(int(round((t - t0) / P)), pad) for t, pad, _ in eventos]
    kicks0 = [st for st, pad in pasos if pad == 0]
    # donde empieza el compas: el desfase (0..15 pasos) que pone mas kicks en tiempo fuerte
    mejor_k, mejor = 0, -1
    for k in range(16):
        sc = sum(2 if (st - k) % 16 == 0 else (1 if (st - k) % 4 == 0 else 0) for st in kicks0)
        if sc > mejor:
            mejor, mejor_k = sc, k
    n_paso = 16 * compases
    ventanas = {}
    for st, pad in pasos:
        w = (st - mejor_k) // n_paso
        ventanas.setdefault(w, set()).add(((st - mejor_k) % n_paso, pad))
    firmas = {}
    for w, cont in ventanas.items():
        firmas.setdefault(frozenset(cont), []).append(w)
    def puntaje(w):
        cont = ventanas[w]
        return (len({p for _, p in cont}), len(firmas[frozenset(cont)]), len(cont), -w)
    w = max(ventanas, key=puntaje)
    inicio = t0 + (mejor_k + w * n_paso) * P - P / 2  # medio paso antes, por los golpes adelantados
    return inicio, largo


def midi_automatico(salida, base, sesion, por_tipo=4, compases=1):
    """MIDI de la bateria: el compas que mejor representa el beat, con todo lo que suena.
    pad 1 = C3 (36). Tiempos reales (con el swing del original) y la fuerza de cada golpe."""
    kit = sorted([g for g in sesion["grupos"] if g["destino"] == "kit"],
                 key=lambda g: (CLASES.index(g["clase"]), -g["n"]))
    pads, cuenta = [], {}
    for g in kit:
        cuenta[g["clase"]] = cuenta.get(g["clase"], 0) + 1
        if cuenta[g["clase"]] <= por_tipo and len(pads) < 16:
            pads.append(g)
    idx = {g["id"]: k for k, g in enumerate(pads)}
    por_clase = {}
    for k, g in enumerate(pads):
        por_clase.setdefault(g["clase"], k)
    crudos = [(m[0], m[1], m[2], m[3]) for m in sesion["marcas"]] + \
             [(e[0], e[1], None, e[2]) for e in sesion.get("extras", [])]
    bpm = detectar_bpm(sesion["marcas"])
    P, t0 = fase_rejilla(sesion["marcas"], bpm)
    eventos, ultimo = [], {}
    for t, c, g, v in sorted(crudos):
        pad = idx.get(g, por_clase.get(c))
        if pad is None or (pad in ultimo and t - ultimo[pad] < 0.03):
            continue
        ultimo[pad] = t
        eventos.append((t, pad, v))
    if not eventos:
        return None, bpm
    ini, largo = elegir_loop(eventos, bpm, t0, compases)
    ppq = 960
    notas = [dict(tick=int(round((t - ini - P / 2) / (60 / bpm) * ppq)), nota=36 + pad, vel=v)
             for t, pad, v in eventos if ini <= t < ini + largo]
    for n in notas:
        n["tick"] = max(0, n["tick"])
    nombre = f"{base} - MIDI {compases} compas {bpm:g} bpm.mid" if compases == 1 else \
             f"{base} - MIDI {compases} compases {bpm:g} bpm.mid"
    path = os.path.join(salida, nombre)
    escribir_midi(path, bpm, ppq, notas, fin=int(round(compases * 4 * ppq)))
    return path, bpm


# ----------------------------------------------------------------- principal
def procesar(path, rapido=False, sensibilidad=1.0, max_por_clase=4, salida=None, drums_sr=None, todo=None, usar_capas=True):
    base = os.path.splitext(os.path.basename(path))[0]
    salida = salida or os.path.join(os.path.dirname(os.path.abspath(__file__)), "Kits", base)

    if drums_sr is None:
        drums, mezcla, sr = separar_drums(path, rapido)
        escribir_wav(os.path.join(salida, "Stems", "drums.wav"), drums, sr)
        escribir_wav(os.path.join(salida, "Stems", "no_drums.wav"), mezcla - drums, sr)
    else:
        drums, sr = drums_sr

    capas = separar_capas(drums, sr) if usar_capas else None
    log("[3/4] Detectando y cortando cada golpe...")
    items = []
    if capas:
        ref_pico = np.percentile(np.abs(drums), 99.9) + 1e-9
        vacias = []
        for nombre, capa in capas.items():
            escribir_wav(os.path.join(salida, "Stems", f"{nombre}.wav"), capa, sr)
            # capa casi vacia = solo restos de otros sonidos: no sacar nada de ahi
            if np.percentile(np.abs(capa), 99.9) < 0.15 * ref_pico:
                vacias.append(nombre)
                continue
            hp = HP_CAPA.get(nombre)
            nuevos = golpes_de_capa(capa, sr, sensibilidad, CAPAS.get(nombre, "Perc"), hp)
            for it in nuevos:
                it["capa"] = nombre
            otras = sum(c for n, c in capas.items() if n != nombre)
            for it in nuevos:
                a, n = it["inicio"], len(it["seg"])
                e_yo = np.sqrt(np.mean(it["seg"] ** 2)) + 1e-9
                ventana_otros = otras[a:a + n]
                e_otros = np.sqrt(np.mean(ventana_otros ** 2))
                it["r"]["otros"] = float(e_otros / e_yo)
                pico_otros = np.abs(ventana_otros).max() if len(ventana_otros) else 0
                if e_otros / e_yo < 0.05 and pico_otros < 0.05 * np.abs(it["seg"]).max():
                    # suena solo en ese momento: tomarlo de la bateria completa,
                    # sin el filtrado que deja la separacion por capas
                    seg = drums[a:a + n].copy()
                    if hp:
                        seg = pasa_altos(seg, sr, hp)
                    fi, fo = int(0.001 * sr), min(int(0.015 * sr), n // 4)
                    seg[:fi] *= np.linspace(0, 1, fi)[:, None]
                    seg[-fo:] *= np.linspace(1, 0, fo)[:, None]
                    it["seg_original"] = seg
            items += nuevos
        if vacias:
            log("      capas casi vacias (no hay ese instrumento en el beat): " + ", ".join(vacias))
        n0 = len(items)
        items = quitar_ecos_entre_capas(items, sr)
        if n0 - len(items):
            log(f"      {n0 - len(items)} golpes repetidos entre capas (eco de otro golpe) quitados")
    else:
        items = golpes_de_capa(drums, sr, sensibilidad)
    log(f"      {len(items)} golpes encontrados")

    # descartar golpes con filtro (barridos de low-pass / high-pass en intros y puentes).
    # Un filtro se pone a todo el beat: si en un tramo VARIOS instrumentos a la vez
    # pierden agudos o graves comparado con el resto de la cancion, ese tramo va fuera.
    filtrados = 0
    capas_de = {}
    for i in items:
        capas_de.setdefault(i.get("capa", i["clase"]), []).append(i)
    ventana = int(2 * sr)
    marcas = {}  # ventana -> {"lp": n_capas, "hp": n_capas}
    for capa, g in capas_de.items():
        if len(g) < 5:
            continue
        bb = np.median([i["r"]["borde_bajo"] for i in g])
        ba = np.median([i["r"]["borde_alto"] for i in g])
        por_v = {}
        for i in g:
            por_v.setdefault(i["inicio"] // ventana, []).append(i)
        for v, gi in por_v.items():
            m = marcas.setdefault(v, {"lp": 0, "hp": 0})
            da = ba - np.median([i["r"]["borde_alto"] for i in gi])
            db = np.median([i["r"]["borde_bajo"] for i in gi]) - bb
            m["lp"] += 2 if da >= 5 else (1 if da >= 3 else 0)
            m["hp"] += 2 if db >= 5 else (1 if db >= 3 else 0)
    malas = {v for v, m in marcas.items() if m["lp"] >= 2 or m["hp"] >= 2}
    if malas:
        log("      tramos con filtro (seg): " + ", ".join(f"{v * 2}-{v * 2 + 2}" for v in sorted(malas)))
    # velocidad (fuerza) de cada golpe, relativa a su tipo: para el MIDI
    for clase in CLASES:
        g = [i for i in items if i["clase"] == clase]
        if g:
            ref = np.percentile([i["r"]["pico"] for i in g], 95) + 1e-9
            for i in g:
                i["vel"] = int(max(20, min(127, round(127 * min(1.0, i["r"]["pico"] / ref) ** 0.6))))
    # los golpes de tramos con filtro no van al kit, pero SI al MIDI (el patron completo)
    extras = []
    for i in items:
        if i["inicio"] // ventana in malas:
            extras.append([round(i["inicio"] / sr, 4), i["clase"], i.get("vel", 100)])
            i["clase"] = None
            filtrados += 1
    items = [i for i in items if i["clase"]]
    if filtrados:
        log(f"      {filtrados} golpes descartados por tener filtro")

    log("[4/4] Clasificando, agrupando repetidos y exportando el kit...")
    import shutil
    for viejo in ("Kit", "Variaciones"):  # limpiar el kit de la vez anterior
        shutil.rmtree(os.path.join(salida, viejo), ignore_errors=True)
    try:  # los pads guardados eran del analisis anterior: ya no sirven
        os.remove(os.path.join(salida, "pads.json"))
    except OSError:
        pass
    if capas:
        # la capa de snare trae snares y claps: se decide por grupo, no golpe por golpe
        sn = [i for i in items if i["clase"] == "Snare"]
        for g in agrupar(sn, 1.5):
            if np.median([i["r"]["rafagas"] for i in g]) >= 2:
                for i in g:
                    i["clase"] = "Clap"
    resumen, hits, grupos_info = {}, [], []
    for clase in CLASES:
        grupo_c = [i for i in items if i["clase"] == clase]
        if not grupo_c:
            continue
        if clase == "Kick" and capas:
            grupos = agrupar(grupo_c, 2.0, "huella")
        else:
            grupos = agrupar(grupo_c, 1.5 if capas else 2.0)
        minimo = max(3, int(0.05 * len(grupo_c)))
        n_kit = n_var = 0
        for g in grupos:
            # al Kit solo van los sonidos que de verdad se repiten; los grupitos
            # raros suelen ser el mismo golpe con otra cosa encima -> Variaciones
            if len(g) >= minimo and len(g) >= 0.3 * len(grupos[0]) and n_kit < max_por_clase:
                n_kit += 1
                carpeta, num = os.path.join("Kit", clase), n_kit
            elif len(g) >= 2 and n_var < 6 and todo is not False:
                n_var += 1
                carpeta, num = os.path.join("Variaciones", clase), n_var
            elif todo:
                n_var += 1
                carpeta, num = os.path.join("Variaciones", clase), n_var
            else:
                carpeta = None
            archivo = None
            orden = ordenar_por_calidad(g, clase)
            gid = len(grupos_info)
            grupos_info.append(dict(
                id=gid, clase=clase, n=len(g),
                destino="kit" if carpeta and carpeta.startswith("Kit") else ("var" if carpeta else None),
                miembros=[dict(a=int(i["inicio"]), n=int(len(i["seg"])),
                               f="drums" if "seg_original" in i else i.get("capa", "drums"),
                               c=i.get("capa", "drums"))
                          for i in orden[:150]]))
            if carpeta:
                rep = orden[0]
                seg = rep.get("seg_original", rep["seg"])
                seg = seg / (np.abs(seg).max() + 1e-9) * 10 ** (-1 / 20)
                archivo = os.path.join(carpeta, f"{clase}_{num:02d} (x{len(g)}).wav")
                escribir_wav(os.path.join(salida, archivo), seg.astype(np.float32), sr)
            grupos_info[-1]["archivo"] = archivo
            # nivel original del golpe (para que el kit conserve el balance kick/snare/hats)
            rep0 = orden[0]
            grupos_info[-1]["nivel"] = round(float(np.abs(rep0.get("seg_original", rep0["seg"])).max()), 4)
            for it in g:
                hits.append(dict(tiempo=round(it["inicio"] / sr, 4), clase=clase,
                                 archivo=archivo, g=gid, vel=it.get("vel", 100)))
        resumen[clase] = dict(golpes=len(grupo_c), kit=n_kit, variaciones=n_var)

    hits.sort(key=lambda h: h["tiempo"])
    # sesion para la ventana con pads
    mono = np.abs(drums).max(axis=1)
    nb = 2400
    paso = max(1, len(mono) // nb)
    onda = mono[: paso * nb].reshape(-1, paso).max(axis=1) if len(mono) >= nb else mono
    fuentes = {"drums": "Stems/drums.wav"}
    if capas:
        fuentes.update({k: f"Stems/{k}.wav" for k in capas})
    elif drums_sr is not None:
        escribir_wav(os.path.join(salida, "Stems", "drums.wav"), drums, sr)
    sesion = dict(version=1, id=int(time.time()), cancion=os.path.basename(path), sr=sr,
                  duracion=round(len(drums) / sr, 3), fuentes=fuentes,
                  filtrados=[[int(v) * 2, int(v) * 2 + 2] for v in sorted(malas)],
                  onda=[round(float(x), 3) for x in onda], grupos=grupos_info,
                  marcas=[[h["tiempo"], h["clase"], h["g"], h["vel"]] for h in hits],
                  extras=extras)
    with open(os.path.join(salida, "sesion.json"), "w", encoding="utf-8") as fh:
        json.dump(sesion, fh, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    try:
        for viejo in os.listdir(salida):
            if viejo.endswith(".mid") and " - MIDI " in viejo:
                os.remove(os.path.join(salida, viejo))
        path_midi, bpm = midi_automatico(salida, base, json.loads(json.dumps(
            sesion, default=lambda o: o.item() if hasattr(o, "item") else str(o))))
        if path_midi:
            log(f"      MIDI de la bateria: {os.path.basename(path_midi)}")
    except Exception as e:
        log(f"      (no pude crear el MIDI: {e})")
    with open(os.path.join(salida, "hits.json"), "w", encoding="utf-8") as fh:
        json.dump(dict(cancion=os.path.basename(path), sr=sr, resumen=resumen, hits=hits), fh, indent=1)

    log("")
    log("=== KIT LISTO ===")
    for c, v in resumen.items():
        log(f"  {c:7s}: {v['kit']} en el Kit, {v['variaciones']} variaciones  ({v['golpes']} golpes en la cancion)")
    log(f"\nCarpeta: {salida}")
    return salida, resumen


class _Tee:
    def __init__(self, *streams):
        self.streams = streams

    def write(self, s):
        for st in self.streams:
            try:
                st.write(s)
                st.flush()
            except Exception:
                pass

    def flush(self):
        pass


def elegir_archivos():
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    files = filedialog.askopenfilenames(
        title="DrumMirror - Elige la(s) cancion(es)",
        filetypes=[("Audio", "*.wav *.mp3 *.flac *.ogg *.aif *.aiff"), ("Todos", "*.*")])
    root.destroy()
    return list(files)


def main():
    aqui = os.path.dirname(os.path.abspath(__file__))
    logf = open(os.path.join(aqui, "log.txt"), "w", encoding="utf-8")
    sys.stdout = _Tee(sys.__stdout__, logf)
    sys.stderr = _Tee(sys.__stderr__, logf)
    log(f"OVNI Drum Extractor | argumentos: {sys.argv[1:]}")

    ap = argparse.ArgumentParser(description="OVNI Drum Extractor - extrae el kit de bateria de una cancion")
    ap.add_argument("archivos", nargs="*", help="cancion(es) wav/mp3/flac")
    ap.add_argument("--rapido", action="store_true", help="modelo rapido (menos calidad)")
    ap.add_argument("--sensibilidad", type=float, default=1.0, help="mas alto = detecta mas golpes")
    ap.add_argument("--max", type=int, default=4, help="max. sonidos por tipo en el Kit")
    ap.add_argument("--todo", action="store_true", help="exportar tambien las variaciones raras")
    a = ap.parse_args()
    if not a.archivos:
        log("Elige la cancion en la ventana que se abrio...")
        a.archivos = elegir_archivos()
        if not a.archivos:
            log("No elegiste ninguna cancion.")
            return
    for f in a.archivos:
        if not os.path.isfile(f):
            log(f"ERROR: no encuentro el archivo: {f}")
            continue
        log(f"\n>>> {os.path.basename(f)}")
        try:
            procesar(f, a.rapido, a.sensibilidad, a.max, todo=True if a.todo else None)
        except Exception:
            import traceback
            log(f"ERROR con {f}:")
            traceback.print_exc()
            sys.exit(1)


if __name__ == "__main__":
    main()
