"""DrumMirror - limpieza de la batería completa.

La IA (Demucs) deja pasar restos de voz, bajo y sintes en el stem de batería.
Aquí se quitan en dos pasos, sin tocar los golpes:
  1) máscara contra el resto de la canción: donde en una frecuencia la canción
     sin batería suena mucho más fuerte que la batería, eso es fuga -> se baja.
  2) quitar lo tonal sostenido (notas de voz/sinte) por encima de ~180 Hz:
     los golpes son ruido corto y ancho, las fugas son líneas largas y finas.
Los graves (kick / 808) no se tocan en el paso 2.
"""
import numpy as np
from scipy.signal import stft, istft
from scipy.ndimage import median_filter, uniform_filter1d

N_FFT, HOP = 4096, 1024


def _espectro(x, sr):
    f, _, Z = stft(x, sr, nperseg=N_FFT, noverlap=N_FFT - HOP, axis=0)
    return f, Z          # Z: (frecuencias, canales, frames)


def limpiar(drums, resto, sr, fuerza=1.0, log=print):
    drums = np.asarray(drums, np.float32)
    resto = np.asarray(resto, np.float32)[: len(drums)]
    if drums.ndim == 1:
        drums, resto = drums[:, None], resto[:, None]
    f, D = _espectro(drums, sr)
    _, N = _espectro(resto, sr)
    PD = np.abs(D) ** 2
    # potencia del resto, mono y suavizada un poco en el tiempo
    PN = uniform_filter1d((np.abs(N) ** 2).mean(1, keepdims=True), 3, axis=2)
    PDm = PD.mean(1, keepdims=True)

    # 1) fuga del resto de la canción
    beta = 0.06 * fuerza                      # cuánto se cree que se cuela
    m1 = PDm / (PDm + beta * PN + 1e-12)
    m1 = np.maximum(m1, 0.08)                 # nunca silencio total (sin artefactos)

    # 2) lo tonal sostenido (voces / sintes) por encima de 180 Hz
    mag = np.sqrt(PDm[:, 0])
    H = median_filter(mag, size=(1, 17))      # largo en el tiempo
    P = median_filter(mag, size=(9, 1))       # ancho en frecuencia
    marg = 2.2 / max(fuerza, 1e-3)
    m2 = P ** 2 / (P ** 2 + (H / marg) ** 2 + 1e-12)
    m2 = np.maximum(m2, 0.15)
    cruce = np.clip((f - 120) / 120, 0, 1)[:, None]   # 120 Hz -> 240 Hz
    m2 = 1 - cruce * (1 - m2)
    m = m1 * m2[:, None, :]

    # 3) compuerta por bandas: lo que queda muy por debajo de los golpes
    #    cercanos (fuga suave entre golpe y golpe) se baja; las colas no se cortan
    #    de golpe porque la ganancia baja con rampa.
    from scipy.ndimage import maximum_filter1d
    Pm = (PDm[:, 0] * m1[:, 0] * m2) + 1e-14
    bandas = np.unique(np.round(np.geomspace(1, len(f) - 1, 64)).astype(int))
    g = np.ones_like(Pm)
    seg = int(round(1.5 * sr / HOP))
    glob = 10 * np.log10(np.percentile(Pm.sum(0), 99.5) + 1e-14)
    for i0, i1 in zip(bandas[:-1], bandas[1:]):
        nb = 10 * np.log10(Pm[i0:i1].sum(0) + 1e-14)
        pico = maximum_filter1d(nb, 2 * seg + 1)
        rel = np.clip((nb - (pico - 38 / fuerza)) / 14, 0, 1)            # -38..-24 dB del golpe cercano
        abso = np.clip((10 * np.log10(Pm[i0:i1].sum(0) + 1e-14) - (glob - 62)) / 12, 0, 1)
        gb = np.maximum(np.minimum(rel, abso), 0.06)
        # que la ganancia suba rápido (ataque) y baje lento (cola natural)
        out = np.empty_like(gb); v = gb[0]
        for k, x in enumerate(gb):
            v = x if x > v else v + (x - v) * 0.25
            out[k] = v
        g[i0:i1] = out
    m = m * g[:, None, :]
    # suavizar la máscara para que no "burbujee"
    m = uniform_filter1d(uniform_filter1d(m, 3, axis=0), 3, axis=2)

    _, y = istft(D * m, sr, nperseg=N_FFT, noverlap=N_FFT - HOP, time_axis=-1, freq_axis=0)
    y = np.moveaxis(y, 0, -1)[: len(drums)] if y.shape[0] == drums.shape[1] else y.T[: len(drums)]
    if len(y) < len(drums):
        y = np.pad(y, ((0, len(drums) - len(y)), (0, 0)))
    return y.astype(np.float32)
