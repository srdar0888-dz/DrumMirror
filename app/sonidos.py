"""DrumMirror - arma el kit final: todos los sonidos distintos de la canción, cada uno UNA vez.

Toma TODOS los golpes que encontró el motor (no solo los 4 primeros de cada tipo),
los compara por cómo suenan (ataque, cuerpo y cómo se apagan) y los junta en
sonidos distintos. Así salen también güira, campana, tambora, congas… que antes
se quedaban fuera por ser menos frecuentes que el sonido principal.

detalle: 0.72 = menos sonidos (junta más) · 0.80 = normal · 0.88 = más sonidos
"""
import json
import os

import numpy as np

import espejo

ORDEN = ["Kick", "Snare", "Clap", "Hat", "Tom", "Cymbal", "Perc"]
NIVELES = {"menos": 0.72, "normal": 0.80, "mas": 0.88}


def _matriz(H):
    """Parecido (0..1) entre todos los golpes a la vez."""
    def cs(X):
        X = X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-12)
        return np.clip(X @ X.T, 0, None)
    A = np.array([h["ataque"] - h["ataque"].mean() for h in H])
    C = np.array([h["cuerpo"] - h["cuerpo"].mean() for h in H])
    E = np.array([h["env"] for h in H])
    dur = np.array([h["dur"] for h in H])
    # comparar el apagado solo donde los dos suenan (un golpe cortado por el
    # siguiente sigue siendo el mismo sonido), pero al menos 80 ms
    nf = np.clip((dur / 0.01).astype(int) - 1, 3, 50)
    k = np.maximum(np.minimum(nf[:, None], nf[None, :]), np.minimum(8, np.maximum(nf[:, None], nf[None, :])))
    S = np.empty((len(H), len(H)))
    for i in range(len(H)):                       # por filas: poca memoria
        cum = np.cumsum(np.abs(E[i][None, :] - E), axis=1)
        S[i] = np.clip(1 - 4 * cum[np.arange(len(H)), k[i] - 1] / k[i], 0, None)
    corto = np.minimum(dur[:, None], dur[None, :]) < 0.12
    sa, sc = cs(A), cs(C)
    return np.where(corto, 0.55 * sa + 0.45 * S, 0.35 * sa + 0.35 * sc + 0.30 * S)


def _cuerpo_ms(x, sr):
    """Cuánto dura de verdad el sonido (ms a menos de 18 dB de su pico). Un clic = muy poco."""
    m = np.abs(x).mean(axis=1) if x.ndim > 1 else np.abs(x)
    h = max(1, int(0.002 * sr))
    n = len(m) // h
    if n < 2:
        return 0.0
    e = 20 * np.log10(np.sqrt((m[:n * h].reshape(n, h) ** 2).mean(1)) + 1e-9)
    return float((e >= e.max() - 18).sum() * 2)


_OCT = np.array([30, 60, 120, 250, 500, 1000, 2000, 4000, 8000, 16000])


def _audible(x, d, sr):
    """dB del golpe frente a la batería completa, en la banda donde el golpe más se nota.
    ~0 = se oye claro; muy negativo = queda tapado por lo demás (no suena)."""
    if len(x) < 64 or len(d) < len(x):
        return -60.0
    n = 1 << int(np.ceil(np.log2(len(x))))
    f = np.fft.rfftfreq(n, 1 / sr)
    X = np.abs(np.fft.rfft(x.mean(1) if x.ndim > 1 else x, n)) ** 2
    D = np.abs(np.fft.rfft(d.mean(1) if d.ndim > 1 else d, n)) ** 2
    bx = np.array([X[(f >= a) & (f < b)].sum() for a, b in zip(_OCT[:-1], _OCT[1:])]) + 1e-15
    bd = np.array([D[(f >= a) & (f < b)].sum() for a, b in zip(_OCT[:-1], _OCT[1:])]) + 1e-15
    propia = bx >= bx.max() * 10 ** (-15 / 10)          # bandas donde el golpe tiene energía
    return float(10 * np.log10((bx / bd)[propia].max()))


def _sin_rebote(x, sr, desde=0.035, sube=8):
    """Si dentro del corte vuelve a sonar otro golpe, cortar justo antes."""
    m = np.abs(x).mean(axis=1) if x.ndim > 1 else np.abs(x)
    h = int(0.005 * sr)
    nf = len(m) // h
    if nf < 10:
        return x
    e = 20 * np.log10(np.sqrt((m[:nf * h].reshape(nf, h) ** 2).mean(1)) + 1e-9)
    pico = int(np.argmax(e[:max(2, int(0.03 * sr / h))]))
    minimo, pos = e[pico], pico
    for k in range(pico + 1, nf):
        if e[k] < minimo:
            minimo, pos = e[k], k
        elif k * h > desde * sr and e[k] - minimo >= sube and e[k] > e[pico] - 40:
            return x[:pos * h + h // 2]
    return x


CAPA_DE = {"Kick": ["kick"], "Snare": ["snare"], "Clap": ["snare"], "Tom": ["toms"], "Hat": ["hh"],
           "Cymbal": ["ride", "crash"], "Perc": ["toms", "snare"]}


def _desde_limpia(f, sr, limpia, capas, vel_de):
    """Corta el sonido de la batería LIMPIA (misma calidad que la pista), en el golpe
    donde menos suenan los demás instrumentos. Si algo más suena encima, se le quita
    con una máscara hecha de las capas (kick/snare/hats...), sin tocar el timbre."""
    from scipy.signal import stft, istft
    mias = [c for c in CAPA_DE.get(f["tipo"], []) if c in capas]
    if not mias:
        raise ValueError("sin capas")
    cands = sorted(f["cand"], key=lambda c: -c["tip"])
    corte = np.percentile([c["tip"] for c in cands], 40) if len(cands) > 3 else -1
    cands = [c for c in cands if c["tip"] >= corte][:80]
    mejor, mpur = None, -1e9
    for c in cands:
        a, n = c["a"], min(c["n"], int(0.15 * sr))
        if a + n > len(limpia):
            continue
        yo = sum(capas[k][a:a + n] for k in mias)
        otros = sum(v[a:a + n] for k, v in capas.items() if k not in mias)
        pur = 10 * np.log10((np.sum(yo ** 2) + 1e-12) / (np.sum(otros ** 2) + 1e-12))
        punt = pur + 25 * (c["tip"] - cands[0]["tip"])          # limpio, pero típico del sonido
        if punt > mpur:
            mpur, mejor, pur_m = punt, c, pur
    if mejor is None:
        raise ValueError("sin candidato")
    a, n = mejor["a"], mejor["n"]
    # inicio exacto del ataque en la pista limpia (unos ms antes de la marca)
    pre = int(0.012 * sr)
    a0 = max(0, a - pre)
    seg = limpia[a0:a + n].astype(np.float64)
    env = np.abs(seg).mean(axis=1)
    pk = env[: pre + int(0.03 * sr)].max() + 1e-12
    ini = int(np.argmax(env >= 0.08 * pk))
    ini = max(0, ini - int(0.0015 * sr))
    seg = seg[ini:]
    a1 = a0 + ini
    if pur_m < 18:   # suena algo más encima: máscara suave hecha de las capas
        yo = sum(capas[k][a1:a1 + len(seg)] for k in mias).astype(np.float64)
        ot = sum(v[a1:a1 + len(seg)] for k, v in capas.items() if k not in mias).astype(np.float64)
        nf, hop = 1024, 128
        _, _, Y = stft(yo, sr, nperseg=nf, noverlap=nf - hop)
        _, _, O = stft(ot, sr, nperseg=nf, noverlap=nf - hop)
        _, _, X = stft(seg, sr, nperseg=nf, noverlap=nf - hop, axis=0)
        M = np.abs(Y) ** 2 / (np.abs(Y) ** 2 + np.abs(O) ** 2 + 1e-12)
        from scipy.ndimage import uniform_filter
        M = np.clip(uniform_filter(M, size=(3, 3)), 0.02, 1)
        _, y = istft(X * M[:, None, :], sr, nperseg=nf, noverlap=nf - hop, time_axis=-1, freq_axis=0)
        y = np.asarray(y)
        y = (y.T if y.shape[0] == seg.shape[1] else y)[: len(seg)]
        if len(y) < len(seg):
            y = np.pad(y, ((0, len(seg) - len(y)), (0, 0)))
        seg = y
    fi = int(0.0008 * sr)
    seg[:fi] *= np.linspace(0, 1, fi)[:, None]
    f["adelanto"] = round((a - a1) / sr, 5)      # el ataque empieza un poco antes de la marca del golpe
    return _cortar(seg, sr, f["tipo"]), a


def _cortar(x, sr, tipo=""):
    # el kick/808 tiene cuerpo largo que "respira": solo cortar si entra otro golpe claro
    x = _sin_rebote(np.array(x, dtype=np.float64), sr, *((0.12, 14) if tipo in ("Kick", "Tom") else (0.035, 8)))
    fo = min(int(0.012 * sr), len(x) // 4)
    if fo > 1:
        x[-fo:] *= np.linspace(1, 0, fo)[:, None]
    return x


def _contar(L, idx):
    c = {}
    for i in idx:
        c[L[i]["gid"]] = c.get(L[i]["gid"], 0) + L[i]["w"]
    return c


def _sumar(cs):
    t = {}
    for c in cs:
        for k, v in c.items():
            t[k] = t.get(k, 0) + v
    return t


def patron(ses, finales, compases=1):
    """El patrón del beat: el compás que mejor lo representa, con los golpes
    exactos (con su swing) de cada sonido final. Devuelve dict o None."""
    import nucleo
    # cada grupo del motor -> el sonido final que más golpes suyos se llevó
    de_grupo = {}
    for k, f in enumerate(finales):
        for gid, w in f["gids"].items():
            if w > de_grupo.get(gid, (None, 0))[1]:
                de_grupo[gid] = (k, w)
    marcas = ses.get("marcas") or []
    if len(marcas) < 8:
        return None
    bpm = nucleo.detectar_bpm(marcas)
    P, t0 = nucleo.fase_rejilla(marcas, bpm)
    eventos, ultimo = [], {}
    for t, c, g, v in sorted(marcas):
        k = de_grupo.get(g, (None, 0))[0]
        if k is None or (k in ultimo and t - ultimo[k] < 0.03):
            continue
        ultimo[k] = t
        eventos.append((t, k, v))
    if not eventos:
        return None
    ini, largo = nucleo.elegir_loop(eventos, bpm, t0, compases)
    pulso = 60 / bpm
    notas = []
    for t, k, v in eventos:
        if ini <= t < ini + largo:
            pos = max(0.0, (t - ini - P / 2) / pulso)          # en tiempos (negras): 0..4
            notas.append(dict(s=finales[k]["nombre"], pos=round(pos, 4), paso=int(round(pos * 4)) % (16 * compases), vel=int(v)))
    # que el compás arranque donde el kick principal cae en los tiempos (como lo pondría un productor)
    n_pasos = 16 * compases
    kick = finales[0]["nombre"] if finales and finales[0]["tipo"] == "Kick" else None
    pk = sorted({n["paso"] for n in notas if n["s"] == kick})
    corr = 0
    if pk:
        corr = max(pk, key=lambda c: (sum((p - c) % 4 == 0 for p in pk), sum((p - c) % n_pasos == 0 for p in pk), -c))
    for n in notas:
        n["pos"] = round(float((n["pos"] - corr / 4) % (4 * compases)), 4)
        n["paso"] = (n["paso"] - corr) % n_pasos
        if n["pos"] > 4 * compases - 0.25 and n["paso"] == 0:   # golpe adelantado del tiempo 1
            n["pos"] = round(n["pos"] - 4 * compases, 4)
    notas.sort(key=lambda n: n["pos"])
    return dict(bpm=float(bpm), compases=compases, inicio=round(float(ini + P / 2 + corr * P), 4), notas=notas,
                golpes=[[round(float(t), 4), int(k), int(v)] for t, k, v in eventos])


def armar(motor, destino, detalle=0.80, log=print):
    from scipy.cluster.hierarchy import fcluster, linkage
    from scipy.spatial.distance import squareform

    ses = json.load(open(os.path.join(motor, "sesion.json"), encoding="utf-8"))
    sr = ses["sr"]
    fuentes = {}

    def fuente(f):
        if f not in fuentes:
            fuentes[f] = espejo.leer(os.path.join(motor, ses["fuentes"][f]))[0].astype(np.float32)
        return fuentes[f]

    # la batería LIMPIA (la misma que suena en la pista): de aquí salen los sonidos finales
    limpia, capas = None, {}
    base = os.path.basename(os.path.dirname(os.path.abspath(destino)))
    p_limpia = os.path.join(os.path.dirname(os.path.abspath(destino)), f"{base} - Drums.wav")
    if os.path.isfile(p_limpia):
        limpia = espejo.leer(p_limpia)[0].astype(np.float32)
        for k in ("kick", "snare", "toms", "hh", "ride", "crash"):
            if k in ses["fuentes"] and os.path.isfile(os.path.join(motor, ses["fuentes"][k])):
                capas[k] = fuente(k).mean(axis=1)
    tiempos = np.array([m[0] for m in ses.get("marcas", [])]) if ses.get("marcas") else np.zeros(0)
    vels = np.array([m[3] for m in ses.get("marcas", [])]) if ses.get("marcas") else np.zeros(0)

    def vel_de(a):
        if a is None or not len(tiempos):
            return 100
        i = int(np.argmin(np.abs(tiempos - a / sr)))
        return int(vels[i]) if abs(tiempos[i] - a / sr) < 0.02 else 100

    # 1) todos los golpes, por tipo
    por = {}
    for g in ses["grupos"]:
        if not g["miembros"]:
            continue
        peso = g["n"] / len(g["miembros"])          # cada muestra vale por varios golpes
        for m in g["miembros"]:
            x = fuente(m["f"])[m["a"]:m["a"] + m["n"]]
            if len(x) < int(0.01 * sr):
                continue
            w0 = x[:int(0.15 * sr)]
            # ¿se oye en la batería completa? (si la batería en ese momento suena
            # mucho más fuerte que este golpe, el golpe queda tapado = no suena)
            k = min(len(x), int(0.1 * sr))
            dref = fuente("drums")[m["a"]:m["a"] + k]
            aud = _audible(x[:k], dref, sr)
            pk = float(np.abs(w0).max()) + 1e-9
            rms = float(np.sqrt((w0 ** 2).mean())) + 1e-9
            por.setdefault(g["clase"], []).append(dict(x=x, w=peso, gid=g["id"], a=m["a"], n=m["n"], h=espejo.huella(x, sr),
                                                       db=20 * np.log10(rms), crest=20 * np.log10(pk / rms),
                                                       ef=_cuerpo_ms(_sin_rebote(x, sr), sr), aud=float(aud)))

    # 2) dentro de cada tipo: juntar los que suenan igual
    reps = []
    for clase, L in por.items():
        total = sum(i["w"] for i in L)
        minimo = max(4, 0.02 * total)               # que de verdad se repita en la canción
        if len(L) == 1:
            if L[0]["w"] >= minimo:
                reps.append(dict(tipo=clase, veces=round(L[0]["w"]), x=L[0]["x"], h=L[0]["h"],
                                 db=L[0]["db"], crest=L[0]["crest"], ef=L[0]["ef"], aud=L[0]["aud"], total=total,
                                 gids={L[0]["gid"]: L[0]["w"]}, cand=[dict(a=L[0]["a"], n=L[0]["n"], tip=1.0)]))
            continue
        S = _matriz([i["h"] for i in L])
        D = np.clip(1 - S, 0, None)
        D = (D + D.T) / 2
        np.fill_diagonal(D, 0)
        lab = fcluster(linkage(squareform(D, checks=False), "average"), 1 - detalle, "distance")
        for l in set(lab):
            idx = np.where(lab == l)[0]
            p = sum(L[i]["w"] for i in idx)
            if p < minimo:
                continue
            # el más típico del grupo, prefiriendo uno completo (no cortado por el siguiente golpe)
            tip = S[np.ix_(idx, idx)].mean(1)
            du = np.array([L[i]["h"]["dur"] for i in idx])
            dbs = np.array([L[i]["db"] for i in idx])
            fuerte = np.clip((dbs - dbs.max()) / 12 + 1, 0, 1)     # preferir un golpe que se oiga bien
            efs = np.array([L[i]["ef"] for i in idx])
            auds = np.array([L[i]["aud"] for i in idx])
            r = L[idx[np.argmax(tip + 0.25 * np.minimum(du, 0.4) / 0.4 + 0.35 * fuerte + 0.3 * np.minimum(efs, 60) / 60
                                + 0.4 * np.clip((auds + 15) / 15, 0, 1))]]
            reps.append(dict(tipo=clase, veces=round(p), x=r["x"], h=r["h"], total=total,
                             db=float(np.percentile(dbs, 75)), crest=float(np.median([L[i]["crest"] for i in idx])),
                             ef=float(r["ef"]), aud=float(np.median(auds)), gids=_contar(L, idx),
                             cand=[dict(a=L[i]["a"], n=L[i]["n"], tip=float(t)) for i, t in zip(idx, tip)]))

    # 3) entre tipos: si dos suenan igual, es el mismo sonido (una sola vez)
    n = len(reps)
    padre = list(range(n))

    def raiz(i):
        while padre[i] != i:
            padre[i] = padre[padre[i]]
            i = padre[i]
        return i
    if n > 1:
        S = _matriz([r["h"] for r in reps])
        for i in range(n):
            for j in range(i + 1, n):
                if S[i, j] >= min(0.93, detalle + 0.05):
                    padre[raiz(i)] = raiz(j)
    grupos = {}
    for i in range(n):
        grupos.setdefault(raiz(i), []).append(reps[i])
    finales = []
    for g in grupos.values():
        g.sort(key=lambda r: -r["veces"])
        vt = {}
        for r in g:
            vt[r["tipo"]] = vt.get(r["tipo"], 0) + r["veces"]
        finales.append(dict(tipo=max(vt, key=vt.get), x=g[0]["x"], veces=sum(r["veces"] for r in g),
                            db=max(r["db"] for r in g), crest=min(r["crest"] for r in g), total=g[0]["total"], ef=g[0]["ef"], aud=max(r["aud"] for r in g),
                            gids=_sumar([r["gids"] for r in g]), cand=g[0]["cand"],
                            juntados=[f"{r['tipo']} ({r['veces']} golpes)" for r in g]))
    # 3b) fuera lo que no suena de verdad: muy bajito (restos de la separación)
    #     o un "clic" sin cuerpo. Lo demás: principal o variación.
    if finales:
        ref = max(f["db"] for f in finales)
        tope = {}                                 # el más fuerte de cada tipo (con cuerpo de verdad)
        for f in finales:
            if f["ef"] >= 28:
                tope[f["tipo"]] = max(tope.get(f["tipo"], -99), f["db"])
        for f in finales:
            tope.setdefault(f["tipo"], f["db"])

        def vacio(f):
            return (f["db"] < ref - 25 or f["db"] < tope[f["tipo"]] - 12 or f["crest"] > 23
                    or f["ef"] < 28 or f["aud"] < -8)
        vacios = [f for f in finales if vacio(f)]
        finales = [f for f in finales if not vacio(f)]
        if vacios:
            log(f"      {len(vacios)} sonidos vacíos o casi mudos descartados")
        por_tipo = {}
        for f in sorted(finales, key=lambda f: -f["veces"]):
            n_p = por_tipo.get(f["tipo"], 0)
            f["principal"] = (n_p < 4 and f["veces"] >= max(8, 0.05 * f["total"]) and f["db"] >= ref - 22 and f["ef"] >= 30 and f["aud"] >= -4) or n_p == 0
            if f["principal"]:
                por_tipo[f["tipo"]] = n_p + 1
    finales.sort(key=lambda f: (not f["principal"], ORDEN.index(f["tipo"]) if f["tipo"] in ORDEN else 99, -f["veces"]))

    # 4) escribir
    import shutil
    shutil.rmtree(destino, ignore_errors=True)
    cuenta, lineas = {}, []
    for f in finales:
        clave = (f["tipo"], f["principal"])
        cuenta[clave] = cuenta.get(clave, 0) + 1
        f["nombre"] = f"{f['tipo']} {cuenta[clave]:02d}" if f["principal"] else f"{f['tipo']} var {cuenta[clave]:02d}"
        f["carpeta"] = f["tipo"] if f["principal"] else os.path.join("Variaciones", f["tipo"])
        x, a_rep = None, None
        f["adelanto"] = 0.0
        if limpia is not None:
            try:
                x, a_rep = _desde_limpia(f, sr, limpia, capas, vel_de)
            except Exception as e:  # si falla, el de la capa
                log(f"      ({f['nombre']}: {e})")
        if x is None:
            x = _cortar(f["x"], sr, f["tipo"])
        pico = float(np.abs(x).max()) + 1e-12
        x = x / pico * 10 ** (-1 / 20)                         # pico a -1 dB
        espejo.escribir(os.path.join(destino, f["carpeta"], f["nombre"] + ".wav"), x, sr)
        # volumen real en la canción: ganancia para un golpe de fuerza 127
        # (el patrón y el MIDI lo usan para sonar con el mismo balance que la pista)
        v_rep = vel_de(a_rep) if a_rep is not None else 100
        f["ganancia"] = (pico / 10 ** (-1 / 20)) / max(0.05, (v_rep / 127) ** (1 / 0.6))
        extra = f"  (junto {len(f['juntados'])} iguales)" if len(f["juntados"]) > 1 else ""
        lineas.append(f"{f['nombre']:<12} suena {f['veces']:>4} veces{extra}")
    for f in finales:
        f["ganancia"] = round(float(min(f["ganancia"], 2.0)), 4)
    golpes = sum(len(L) for L in por.values())
    np_ = sum(f["principal"] for f in finales)
    log(f"      {golpes} golpes revisados -> {np_} principales + {len(finales) - np_} variaciones")
    try:
        pat = patron(ses, finales)
    except Exception as e:  # el patrón es un extra: si falla, el kit sigue
        log(f"      (no se pudo sacar el patrón: {e})")
        pat = None
    return finales, lineas, pat
