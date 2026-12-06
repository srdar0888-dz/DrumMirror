"""DrumMirror - quitar replicas: deja cada sonido de bateria una sola vez."""
import numpy as np, os, re

BANDAS = np.geomspace(30, 16000, 41)

def mono(x):
    return x.mean(axis=1) if x.ndim > 1 else x

def huella(x, sr):
    """Huella de un golpe: color del ataque, color del cuerpo y como se apaga."""
    y = mono(np.asarray(x, dtype=np.float64))
    y = y / (np.abs(y).max() + 1e-12)
    a = int(np.argmax(np.abs(y) > 0.1))          # alinear al inicio real
    y = y[a:]
    def color(seg):
        if len(seg) < 64:
            return np.zeros(40)
        n = max(16384, 1 << int(np.ceil(np.log2(len(seg)))))
        f = np.fft.rfftfreq(n, 1 / sr)
        p = np.abs(np.fft.rfft(seg * np.hanning(len(seg)), n)) ** 2
        b = np.array([p[(f >= lo) & (f < hi)].sum() for lo, hi in zip(BANDAS[:-1], BANDAS[1:])])
        b = 10 * np.log10(b + 1e-12)
        return np.maximum(b - b.max(), -60) / 60 + 1   # 0..1 relativo al pico
    ataque = color(y[:int(.04 * sr)])
    cuerpo = color(y[int(.04 * sr):int(.25 * sr)])
    h = int(.01 * sr)
    env = [np.sqrt(np.mean(y[i:i + h] ** 2) + 1e-12) for i in range(0, min(len(y) - h, int(.5 * sr)), h)]
    env = np.array(env + [1e-6] * (50 - len(env)))[:50]
    env = np.maximum(20 * np.log10(env / env.max()), -60) / 60 + 1
    dur = len(y) / sr
    return dict(ataque=ataque, cuerpo=cuerpo, env=env, dur=dur)

def _cos(a, b):
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-12))

def parecido(h1, h2):
    """0..1: que tan iguales suenan dos golpes."""
    s_at = _cos(h1["ataque"] - h1["ataque"].mean(), h2["ataque"] - h2["ataque"].mean())
    s_cu = _cos(h1["cuerpo"] - h1["cuerpo"].mean(), h2["cuerpo"] - h2["cuerpo"].mean())
    d_env = np.mean(np.abs(h1["env"] - h2["env"]))           # 0 = igual
    s_env = max(0.0, 1 - d_env * 4)
    return 0.35 * max(s_at, 0) + 0.35 * max(s_cu, 0) + 0.30 * s_env, dict(ataque=s_at, cuerpo=s_cu, env=s_env)


def leer(path):
    try:
        import soundfile as sf
        x, sr = sf.read(path, always_2d=True, dtype="float64")
    except ImportError:  # solo para pruebas sin soundfile
        from scipy.io import wavfile
        sr, x = wavfile.read(path)
        esc = {"int16": 32768.0, "int32": 2147483648.0}.get(str(x.dtype), 1.0)
        x = (x / esc).astype(np.float64)
        x = x[:, None] if x.ndim == 1 else x
    return x, sr


def escribir(path, x, sr):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        import soundfile as sf
        sf.write(path, x.astype(np.float32), sr, subtype="PCM_24")
    except ImportError:
        from scipy.io import wavfile
        wavfile.write(path, sr, x.astype(np.float32))


def depurar(kit_dir, destino, umbral=0.85, log=print):
    """Lee Kit/<Tipo>/<Tipo>_NN (xVECES).wav y deja cada sonido UNA vez en destino/<Tipo>/.
    Junta los que suenan igual aunque esten en tipos distintos (ej. el mismo golpe como Snare y Clap)."""
    sonidos = []
    for tipo in sorted(os.listdir(kit_dir)):
        d = os.path.join(kit_dir, tipo)
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            if not f.lower().endswith(".wav"):
                continue
            m = re.search(r"\(x(\d+)\)", f)
            x, sr = leer(os.path.join(d, f))
            sonidos.append(dict(tipo=tipo, archivo=f, veces=int(m.group(1)) if m else 1, x=x, sr=sr, h=huella(x, sr)))
    # grupos de sonidos iguales (si A~B y B~C, los tres son el mismo)
    n = len(sonidos)
    padre = list(range(n))
    def raiz(i):
        while padre[i] != i:
            padre[i] = padre[padre[i]]
            i = padre[i]
        return i
    for i in range(n):
        for j in range(i + 1, n):
            s, _ = parecido(sonidos[i]["h"], sonidos[j]["h"])
            if s >= umbral:
                padre[raiz(i)] = raiz(j)
    grupos = {}
    for i in range(n):
        grupos.setdefault(raiz(i), []).append(sonidos[i])
    finales = []
    for g in grupos.values():
        g.sort(key=lambda s: -s["veces"])
        veces_tipo = {}
        for s in g:
            veces_tipo[s["tipo"]] = veces_tipo.get(s["tipo"], 0) + s["veces"]
        tipo = max(veces_tipo, key=veces_tipo.get)
        rep = g[0]
        finales.append(dict(tipo=tipo, x=rep["x"], sr=rep["sr"], veces=sum(s["veces"] for s in g),
                            juntados=[f"{s['tipo']}/{s['archivo']}" for s in g]))
    orden = ["Kick", "Snare", "Clap", "Hat", "Tom", "Cymbal", "Perc"]
    finales.sort(key=lambda f: (orden.index(f["tipo"]) if f["tipo"] in orden else 99, -f["veces"]))
    cuenta, lineas = {}, []
    for f in finales:
        cuenta[f["tipo"]] = cuenta.get(f["tipo"], 0) + 1
        nombre = f"{f['tipo']} {cuenta[f['tipo']]:02d}"
        x = f["x"] / (np.abs(f["x"]).max() + 1e-12) * 10 ** (-1 / 20)   # pico a -1 dB
        escribir(os.path.join(destino, f["tipo"], nombre + ".wav"), x, f["sr"])
        f["nombre"] = nombre
        extra = f"  (junto {len(f['juntados'])} iguales)" if len(f["juntados"]) > 1 else ""
        lineas.append(f"{nombre:<12} suena {f['veces']:>4} veces{extra}")
    log(f"      {n} sonidos -> {len(finales)} sin repetir")
    return finales, lineas
