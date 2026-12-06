# -*- coding: utf-8 -*-
"""
Motor de separación SIN PyTorch (ONNX Runtime + numpy).

Hace lo mismo que Demucs (htdemucs_ft, especialista de drums) y DrumSep (MDX23C),
pero la red neuronal corre en ONNX Runtime (liviano, ~50 MB) y el espectrograma
(STFT / ISTFT) se calcula aquí con numpy, igual que torch.
"""
import math
import os
import random

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
MODELOS = os.environ.get("DRUMMIRROR_MODELOS") or os.path.join(AQUI, "modelos")  # instalado: lo indica el plugin


# ------------------------------------------------------------------ STFT igual a torch
def _hann(n):
    # torch.hann_window(n) periódica
    return (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(n) / n)).astype(np.float32)


def stft(x, n_fft, hop, normalized):
    """x: (canales, muestras) -> (canales, n_fft//2+1, frames) complejo. center=True, reflect."""
    w = _hann(n_fft)
    x = np.pad(x, ((0, 0), (n_fft // 2, n_fft // 2)), mode="reflect")
    n = 1 + (x.shape[-1] - n_fft) // hop
    idx = np.arange(n_fft)[None, :] + hop * np.arange(n)[:, None]
    fr = x[:, idx] * w  # (c, frames, n_fft)
    z = np.fft.rfft(fr, axis=-1).transpose(0, 2, 1)
    if normalized:
        z = z / np.sqrt(n_fft)
    return z.astype(np.complex64)


def istft(z, n_fft, hop, length, normalized):
    """z: (canales, n_fft//2+1, frames) -> (canales, length). center=True."""
    w = _hann(n_fft)
    if normalized:
        z = z * np.sqrt(n_fft)
    fr = np.fft.irfft(z.transpose(0, 2, 1), n=n_fft, axis=-1).astype(np.float32) * w
    c, n, _ = fr.shape
    total = n_fft + hop * (n - 1)
    out = np.zeros((c, total), np.float32)
    env = np.zeros(total, np.float32)
    for i in range(n):
        out[:, i * hop:i * hop + n_fft] += fr[:, i]
        env[i * hop:i * hop + n_fft] += w * w
    a = n_fft // 2
    out = out[:, a:a + length]
    env = env[a:a + length]
    out = out / np.where(env > 1e-11, env, 1.0)
    if out.shape[-1] < length:
        out = np.pad(out, ((0, 0), (0, length - out.shape[-1])))
    return out


# ------------------------------------------------------------------ sesiones ONNX
_SESIONES = {}


# Qué acelerador usar con cada modelo (medido en Mac: Demucs va más rápido en CPU,
# DrumSep en la GPU por CoreML). Si el acelerador falla, se usa el CPU.
_GPU = {"drumsep.onnx": ["CoreMLExecutionProvider", "CUDAExecutionProvider", "DmlExecutionProvider"]}
_OPC = {"CoreMLExecutionProvider": {"ModelFormat": "MLProgram", "MLComputeUnits": "ALL"}}


def sesion(nombre):
    if nombre not in _SESIONES:
        import onnxruntime as ort
        op = ort.SessionOptions()
        op.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        op.intra_op_num_threads = os.cpu_count() or 4
        op.log_severity_level = 3
        ruta = os.path.join(MODELOS, nombre)
        hay = ort.get_available_providers()
        for p in _GPU.get(nombre, []):
            if p in hay:
                try:
                    _SESIONES[nombre] = ort.InferenceSession(
                        ruta, op, providers=[(p, _OPC.get(p, {})), "CPUExecutionProvider"])
                    break
                except Exception:
                    pass
        if nombre not in _SESIONES:
            _SESIONES[nombre] = ort.InferenceSession(ruta, op, providers=["CPUExecutionProvider"])
    return _SESIONES[nombre]


# ------------------------------------------------------------------ Demucs (drums)
DM_SR = 44100
DM_NFFT = 4096
DM_HOP = 1024
DM_SEG = int(39 / 5 * DM_SR)  # 7.8 s, el largo con el que se entrenó


def _demucs_uno(seg):
    """seg: (2, DM_SEG) normalizado -> drums (2, DM_SEG)."""
    L = seg.shape[-1]
    hl = DM_HOP
    le = int(math.ceil(L / hl))
    pad = hl // 2 * 3
    x = np.pad(seg, ((0, 0), (pad, pad + le * hl - L)), mode="reflect")
    z = stft(x, DM_NFFT, hl, True)[:, :-1, :][:, :, 2:2 + le]  # (2, 2048, le)
    mag = np.stack([z.real, z.imag], 1).reshape(1, 4, z.shape[1], le).astype(np.float32)
    spec, wave = sesion("demucs_drums.onnx").run(None, {"mix": seg[None].astype(np.float32), "mag": mag})
    s = spec[0].reshape(2, 2, z.shape[1], le)
    zo = s[:, 0] + 1j * s[:, 1]
    zo = np.pad(zo, ((0, 0), (0, 1), (2, 2)))
    le2 = hl * int(math.ceil(L / hl)) + 2 * pad
    xs = istft(zo, DM_NFFT, hl, le2, True)[:, pad:pad + L]
    return wave[0] + xs


def _tomar(base, inicio, largo):
    """Como TensorChunk.padded: toma base[inicio:inicio+largo] rellenando con ceros afuera."""
    a, b = max(0, inicio), min(base.shape[-1], inicio + largo)
    out = base[:, a:b]
    return np.pad(out, ((0, 0), (a - inicio, inicio + largo - b)))


def _split(base, off0, largo, overlap=0.25, progreso=None):
    """Igual que demucs.apply_model(split=True) sobre base[off0:off0+largo]."""
    L = DM_SEG
    stride = int((1 - overlap) * L)
    out = np.zeros((2, largo), np.float32)
    suma = np.zeros(largo, np.float32)
    w = np.concatenate([np.arange(1, L // 2 + 1), np.arange(L - L // 2, 0, -1)]).astype(np.float32)
    w = w / w.max()
    offs = list(range(0, largo, stride))
    for n, o in enumerate(offs):
        cl = min(largo - o, L)
        delta = L - cl
        seg = _tomar(base, off0 + o - delta // 2, L)  # relleno con el audio vecino, como demucs
        r = _demucs_uno(seg)
        r = r[:, delta // 2:delta // 2 + cl]
        out[:, o:o + cl] += w[:cl] * r
        suma[o:o + cl] += w[:cl]
        if progreso:
            progreso(n + 1, len(offs))
    return out / suma


def demucs_drums(x, shifts=1, progreso=None):
    """x: (2, muestras) normalizado (como en nucleo.separar_drums) -> drums (2, muestras)."""
    largo = x.shape[-1]
    if not shifts:
        return _split(x, 0, largo, progreso=progreso)
    ms = int(0.5 * DM_SR)
    base = _tomar(x, -ms, largo + 2 * ms)
    out = 0
    for _ in range(shifts):
        off = random.randint(0, ms)
        ln = largo + ms - off
        out = out + _split(base, off, ln, progreso=progreso)[:, ms - off:]
    return out / shifts


# ------------------------------------------------------------------ DrumSep (capas)
DS_NFFT = 2048
DS_HOP = 512
DS_DIMF = 1024
DS_DIMT = 256
DS_CAPAS = ["kick", "snare", "toms", "hh", "ride", "crash"]


def _drumsep_lote(chunks):
    """chunks: (b, 2, chunk) -> (b, 6, 2, chunk)."""
    b = chunks.shape[0]
    z = stft(chunks.reshape(b * 2, -1), DS_NFFT, DS_HOP, False)  # (b*2, 1025, 256)
    z = z.reshape(b, 2, z.shape[1], z.shape[2])
    spec = np.stack([z.real, z.imag], 2).reshape(b, 4, z.shape[2], z.shape[3])[:, :, :DS_DIMF]
    out = sesion("drumsep.onnx").run(None, {"spec": spec.astype(np.float32)})[0]  # (b, 6, 4, 1024, 256)
    n = DS_NFFT // 2 + 1
    out = np.pad(out, ((0, 0), (0, 0), (0, 0), (0, n - DS_DIMF), (0, 0)))
    out = out.reshape(b, 6, 2, 2, n, out.shape[-1])
    zc = out[:, :, :, 0] + 1j * out[:, :, :, 1]  # (b, 6, 2, n, t)
    largo = DS_HOP * (out.shape[-1] - 1)
    w = istft(zc.reshape(-1, n, out.shape[-1]), DS_NFFT, DS_HOP, largo, False)
    return w.reshape(b, 6, 2, largo)


def drumsep(drums, overlap=4, lote=1, progreso=None):
    """drums: (muestras, 2) a 44100 -> {capa: (muestras, 2)}. Igual que mdxnet_infer.separate."""
    mix = drums.T.astype(np.float32)
    chunk = DS_HOP * (DS_DIMT - 1)
    hop = chunk // overlap
    n = mix.shape[1]
    pad = hop - (n - chunk) % hop
    mix = np.concatenate([np.zeros((2, chunk - hop), np.float32), mix,
                          np.zeros((2, pad + chunk - hop), np.float32)], 1)
    starts = list(range(0, mix.shape[1] - chunk + 1, hop))
    acc = np.zeros((6, 2, mix.shape[1]), np.float32)
    for i in range(0, len(starts), lote):
        grupo = starts[i:i + lote]
        res = _drumsep_lote(np.stack([mix[:, s:s + chunk] for s in grupo]))
        for s, r in zip(grupo, res):
            acc[..., s:s + chunk] += r
        if progreso:
            progreso(min(i + lote, len(starts)), len(starts))
    out = acc[..., chunk - hop:-(pad + chunk - hop)] / overlap
    return {k: out[j].T for j, k in enumerate(DS_CAPAS)}
