# -*- coding: utf-8 -*-
"""DrumMirror - ventana para probar la Parte 1 (localhost:8770)."""
import json
import os
import sys
import threading
import time
import traceback
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
# También se pueden dar como argumentos (así los pasa el plugin en Windows, donde no hay variables de entorno fáciles):
#   --datos <carpeta> --config <carpeta> --modelos <carpeta>
for _i, _a in enumerate(sys.argv):
    _var = {"--datos": "DRUMMIRROR_DATOS", "--config": "DRUMMIRROR_CONFIG", "--modelos": "DRUMMIRROR_MODELOS"}.get(_a)
    if _var and _i + 1 < len(sys.argv):
        os.environ[_var] = sys.argv[_i + 1]
# Instalado: el programa va en /Library/Application Support/DrumMirror/app y los datos de cada usuario
# en ~/Music/DrumMirror (canciones y resultados) y ~/Library/Application Support/DrumMirror (preferencias).
# En desarrollo (sin estas variables) todo queda en esta misma carpeta, como antes.
DATOS = os.environ.get("DRUMMIRROR_DATOS") or AQUI
CONFIG = os.environ.get("DRUMMIRROR_CONFIG") or AQUI
RES = os.path.join(DATOS, "Resultados")
ENTRADA = os.path.join(DATOS, "Entrada")
for _d in (RES, ENTRADA, CONFIG):
    os.makedirs(_d, exist_ok=True)
PUERTO = int(os.environ.get("DRUMMIRROR_PUERTO") or 8770)   # pruebas de desarrollo: otro puerto, sin tocar el DrumMirror instalado
LEGAL = os.path.join(AQUI, "legal")
TERMINOS_VERSION = "1.0"   # si cambian los términos, sube este número y se vuelven a pedir
ACEPTACION = os.path.join(CONFIG, "aceptacion_terminos.json")
CANDADO = threading.Lock()
ESTADO = {"ocupado": False, "log": [], "ultimo": None, "error": None}


class Captura:
    def __init__(self, real):
        self.real = real

    def write(self, t):
        try:
            self.real.write(t)
        except Exception:
            pass
        for ln in t.splitlines():
            if ln.strip():
                ESTADO["log"].append(ln)
        del ESTADO["log"][:-400]

    def flush(self):
        pass


# NUEVO: cuánto falta. Segundos por cada minuto de canción en cada etapa;
# se ajusta solo a esta computadora después de cada canción (tiempos.json).
TIEMPOS = os.path.join(CONFIG, "tiempos.json")
POR_DEFECTO = {"demucs": 7.0, "drumsep": 16.0, "despues": 8.0}


def ritmos():
    try:
        with open(TIEMPOS, encoding="utf-8") as fh:
            return {**POR_DEFECTO, **json.load(fh)}
    except Exception:
        return dict(POR_DEFECTO)


def faltan():
    nuc = sys.modules.get("nucleo")
    P = getattr(nuc, "PROGRESO", None) if nuc else None
    if not ESTADO["ocupado"] or not P or not P.get("minutos") or "etapa" not in P:
        return None
    m, r, e, ahora = P["minutos"], ritmos(), P["etapa"], time.time()

    def resto_de(et):
        if P.get("t1") and P.get("hecho", 0) >= 2:
            return (ahora - P["t1"]) / (P["hecho"] - 1) * (P["total"] - P["hecho"])
        return max(0.0, r[et] * m - (ahora - P["desde"]))
    if e == "demucs":
        return resto_de("demucs") + (r["drumsep"] + r["despues"]) * m
    if e == "drumsep":
        return resto_de("drumsep") + r["despues"] * m
    return max(0.0, r["despues"] * m - (ahora - P["desde"]))


def anotar_tiempos():
    nuc = sys.modules.get("nucleo")
    P = getattr(nuc, "PROGRESO", None) if nuc else None
    if not P or not P.get("minutos") or P.get("etapa") != "resto":
        return
    t = dict(P.get("tiempos", {}))
    t["despues"] = time.time() - P["desde"]
    viejo = ritmos()
    nuevo = {k: round((viejo[k] + t[k] / P["minutos"]) / 2, 2) for k in POR_DEFECTO if k in t}
    try:
        with open(TIEMPOS, "w", encoding="utf-8") as fh:
            json.dump({**viejo, **nuevo}, fh)
    except Exception:
        pass
    P.clear()


def trabajar(path):
    ESTADO.update(ocupado=True, error=None)
    try:
        import drummirror
    except Exception:
        ESTADO.update(ocupado=False, error=traceback.format_exc().splitlines()[-1])
        return
    getattr(sys.modules.get("nucleo"), "PROGRESO", {}).clear()
    viejo = sys.stdout, sys.stderr
    sys.stdout = Captura(sys.__stdout__)
    sys.stderr = Captura(sys.__stderr__)
    try:
        destino = drummirror.extraer(path, abrir=False)
        ESTADO["ultimo"] = os.path.basename(destino)
        anotar_tiempos()
    except Exception:
        ESTADO["error"] = traceback.format_exc().splitlines()[-1]
        traceback.print_exc()
    finally:
        sys.stdout, sys.stderr = viejo
        ESTADO["ocupado"] = False


def seguro(nombre):
    nombre = os.path.basename(nombre)
    return "".join(c for c in nombre if c not in '<>:"/\\|?*').strip() or "cancion"


def ruta_res(r, rel=""):
    base = os.path.realpath(os.path.join(RES, seguro(r)))
    p = os.path.realpath(os.path.join(base, rel))
    if not (p == base or p.startswith(base + os.sep)):
        raise ValueError("ruta invalida")
    return p


def abrir(path):
    if sys.platform == "darwin":
        os.system(f'open "{path}"')
    elif sys.platform.startswith("win"):
        os.startfile(path)  # noqa


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def enviar(self, code, body, tipo="application/json", descarga=None):
        if not isinstance(body, (bytes, bytearray)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if descarga:
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(descarga))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        try:
            if u.path in ("/", "/index.html"):
                return self.enviar(200, open(os.path.join(AQUI, "ui.html"), "rb").read(), "text/html; charset=utf-8")
            if u.path == "/api/resultados":
                lista = []
                if os.path.isdir(RES):
                    for d in os.listdir(RES):
                        f = os.path.join(RES, d, "resultado.json")
                        if os.path.isfile(f):
                            lista.append([d, os.path.getmtime(f)])
                lista.sort(key=lambda x: -x[1])
                return self.enviar(200, [x[0] for x in lista])
            if u.path == "/api/resultado":
                return self.enviar(200, open(ruta_res(q["r"], "resultado.json"), "rb").read())
            if u.path == "/api/archivo":
                p = ruta_res(q["r"], q["p"])
                return self.enviar(200, open(p, "rb").read(), "audio/wav",
                                   descarga=os.path.basename(p) if q.get("bajar") else None)
            if u.path == "/api/rearmar":
                if ESTADO["ocupado"]:
                    return self.enviar(409, {"error": "Espera a que termine la canción que se está procesando"})
                import drummirror
                destino = ruta_res(q["r"])
                nivel = q.get("nivel", "normal")
                with CANDADO:   # una canción a la vez (si no, se pisan los archivos)
                    finales, pat = drummirror.armar_kit(destino, nivel, log=lambda *a: None)
                    datos = drummirror.guardar(destino, os.path.basename(destino), finales, nivel=nivel, patron=pat)
                return self.enviar(200, datos)
            if u.path == "/api/zip":
                import io
                import zipfile
                destino = ruta_res(q["r"])
                nombre = os.path.basename(destino)
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
                    d = os.path.join(destino, f"{nombre} - Drums.wav")
                    if os.path.isfile(d):
                        z.write(d, f"{nombre} - DrumMirror/{nombre} - Drums.wav")
                    sueltos = os.path.join(destino, "Drums sueltos")
                    for raiz, _, archivos in os.walk(sueltos):
                        for f in sorted(archivos):
                            if f.lower().endswith(".wav"):
                                p = os.path.join(raiz, f)
                                z.write(p, f"{nombre} - DrumMirror/Drums sueltos/" + os.path.relpath(p, sueltos))
                return self.enviar(200, buf.getvalue(), "application/zip",
                                   descarga=f"{nombre} - DrumMirror.zip")
            if u.path == "/api/recorte":
                # NUEVO: recorta un pedazo de un audio del resultado (la selección de la onda), sin límite de largo
                import soundfile as sf
                base = ruta_res(q["r"])
                origen = ruta_res(q["r"], q["p"])
                info = sf.info(origen)
                ini = max(0.0, float(q["ini"]))
                fin = min(info.duration, float(q["fin"]))
                datos, sr = sf.read(origen, start=int(ini * info.samplerate),
                                    frames=max(1, int((fin - ini) * info.samplerate)), dtype="float32", always_2d=True)
                nombre = seguro(q.get("nombre", "Seleccion.wav"))
                destino = os.path.join(base, "_selecciones", nombre)
                os.makedirs(os.path.dirname(destino), exist_ok=True)
                sf.write(destino, datos, sr, subtype="PCM_24")
                if q.get("bajar"):
                    return self.enviar(200, open(destino, "rb").read(), "audio/wav", descarga=nombre)
                return self.enviar(200, {"p": os.path.relpath(destino, base)})
            if u.path == "/api/drumrack":
                # NUEVO: Drum Rack de Ableton con todos los sonidos en sus pads
                import drumrack
                with CANDADO:
                    p = drumrack.crear(ruta_res(q["r"]))
                return self.enviar(200, open(p, "rb").read(), "application/octet-stream",
                                   descarga=os.path.basename(p))
            if u.path.startswith("/legal/"):
                # NUEVO: documentos legales (términos, privacidad, avisos y licencias)
                nombre = urllib.parse.unquote(u.path[len("/legal/"):])
                f = os.path.realpath(os.path.join(LEGAL, nombre))
                if not f.startswith(os.path.realpath(LEGAL) + os.sep) or not os.path.isfile(f):
                    return self.enviar(404, {"error": "no existe"})
                return self.enviar(200, open(f, "rb").read(), "text/plain; charset=utf-8")
            if u.path == "/api/aceptacion":
                try:
                    with open(ACEPTACION, encoding="utf-8") as fh:
                        a = json.load(fh)
                except Exception:
                    a = {}
                return self.enviar(200, {"aceptado": a.get("version") == TERMINOS_VERSION, "version": TERMINOS_VERSION, "fecha": a.get("fecha")})
            if u.path == "/api/abrirlegal":
                abrir(LEGAL)
                return self.enviar(200, {"ok": True})
            if u.path == "/api/estado":
                try:
                    f = faltan()
                except Exception:
                    f = None
                mod = os.environ.get("DRUMMIRROR_MODELOS") or os.path.join(AQUI, "modelos")
                ok = all(os.path.isfile(os.path.join(mod, m)) for m in ("demucs_drums.onnx", "drumsep.onnx"))
                return self.enviar(200, {**ESTADO, "faltan": None if f is None else round(f), "modelos_ok": ok})
            if u.path == "/api/abrir":
                abrir(ruta_res(q["r"], q.get("p", "")))
                return self.enviar(200, {"ok": True})
            if u.path == "/api/apagar":
                self.enviar(200, {"ok": True})
                threading.Thread(target=lambda: (time.sleep(.3), os._exit(0)), daemon=True).start()
                return
            return self.enviar(404, {"error": "no existe"})
        except Exception as e:
            return self.enviar(500, {"error": str(e)})

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        n = int(self.headers.get("Content-Length", 0))
        try:
            if u.path == "/api/log":
                txt = self.rfile.read(min(n, 4000)).decode("utf-8", "replace")
                with open(os.path.join(CONFIG, "errores.txt"), "a", encoding="utf-8") as fh:
                    fh.write(time.strftime("%H:%M:%S ") + txt.replace("\n", " | ") + "\n")
                return self.enviar(200, {"ok": True})
            if u.path == "/api/aceptacion":
                # NUEVO: el usuario aceptó los términos (se guarda la versión y la fecha en este equipo)
                with open(ACEPTACION, "w", encoding="utf-8") as fh:
                    json.dump({"version": TERMINOS_VERSION, "fecha": time.strftime("%Y-%m-%d %H:%M:%S")}, fh)
                return self.enviar(200, {"ok": True})
            if u.path == "/api/patron":
                # NUEVO: guarda el patrón editado a mano (y el original para poder volver)
                datos = json.loads(self.rfile.read(n).decode("utf-8"))
                f = ruta_res(urllib.parse.parse_qs(u.query)["r"][0], "resultado.json")
                with CANDADO:
                    with open(f, encoding="utf-8") as fh:
                        res = json.load(fh)
                    pat = res.setdefault("patron", {})
                    pat["golpes"] = [[float(g[0]), int(g[1]), int(g[2])] for g in datos["golpes"]]
                    if datos.get("golpes_original"):
                        pat.setdefault("golpes_original", datos["golpes_original"])
                    else:
                        pat.pop("golpes_original", None)
                    tmp = f + ".tmp"
                    with open(tmp, "w", encoding="utf-8") as fh:
                        json.dump(res, fh, ensure_ascii=False, indent=1)
                    os.replace(tmp, f)
                return self.enviar(200, {"ok": True})
            if u.path == "/api/subir":
                if ESTADO["ocupado"]:
                    return self.enviar(409, {"error": "Ya estoy procesando otra canción"})
                # marcar ocupado YA, antes de que la ventana pregunte el estado
                ESTADO.update(ocupado=True, log=["Recibiendo canción..."], error=None)
                nombre = seguro(urllib.parse.unquote(self.headers.get("X-Nombre", "cancion.wav")))
                os.makedirs(ENTRADA, exist_ok=True)
                path = os.path.join(ENTRADA, nombre)
                with open(path, "wb") as fh:
                    resto = n
                    while resto > 0:
                        t = self.rfile.read(min(resto, 1 << 20))
                        if not t:
                            break
                        fh.write(t)
                        resto -= len(t)
                ESTADO["log"].append("Cargando la IA (unos segundos)...")
                threading.Thread(target=trabajar, args=(path,), daemon=True).start()
                return self.enviar(200, {"ok": True})
            return self.enviar(404, {"error": "no existe"})
        except Exception as e:
            ESTADO["ocupado"] = False
            return self.enviar(500, {"error": str(e)})


def main():
    url = f"http://localhost:{PUERTO}"
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PUERTO), H)
    except OSError:  # ya estaba abierto: lo cierro y tomo su lugar
        try:
            import urllib.request
            urllib.request.urlopen(url + "/api/apagar", timeout=2)
            time.sleep(1)
        except Exception:
            pass
        srv = ThreadingHTTPServer(("127.0.0.1", PUERTO), H)
    print(f"DrumMirror listo en {url}  (no cierres esta ventana)")
    if "--sin-navegador" not in sys.argv:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    srv.serve_forever()


if __name__ == "__main__":
    main()
