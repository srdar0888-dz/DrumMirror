# DrumMirror — Avisos de terceros / Third-party notices

**Versión 1.0 — 29 de noviembre de 2026**

DrumMirror es posible gracias al trabajo de otras personas y proyectos. Aquí están sus créditos y licencias. Los textos completos de las licencias están en la carpeta `licencias/`.

*DrumMirror is made possible by the work of other people and projects. Their credits and licenses are listed below. Full license texts are in the `licencias/` folder.*

## Modelos de inteligencia artificial / AI models

Los modelos **no son del autor de DrumMirror**. Se usan con crédito, de forma gratuita y sin fines comerciales. Si eres autor de alguno de estos modelos y quieres que se retire o se cambie la forma de uso, escribe a srdar0888@gmail.com.

*The models **do not belong to DrumMirror's author**. They are used with credit, free of charge and non-commercially. If you are an author of one of these models and want it removed or used differently, write to srdar0888@gmail.com.*

| Modelo / Model | Autores / Authors | Uso en DrumMirror | Condiciones / Terms |
|---|---|---|---|
| **Demucs v4 — htdemucs_ft** (submodelo de batería / drums sub-model) | Alexandre Défossez — Meta Platforms, Inc. | Separar la batería de la canción / separating drums from the song | Código: MIT (`licencias/demucs-LICENSE.txt`). Pesos del modelo: el autor indicó que se ofrecen con fines de investigación; **no se incluyen en el código** y se descargan aparte. *Code: MIT. Model weights: stated by the author as provided for research purposes; **not bundled with the code**, downloaded separately.* |
| **DrumSep — MDX23C** (6 capas: kick, snare, toms, hh, ride, crash) | aufr33 & jarredou | Separar las capas de la batería / separating drum layers | Arquitectura MDX23C / TFC-TDF v3: MIT (KUIELab; Roman Solovyev / ZFTurbo — `licencias/mdxnet_infer-LICENSE.txt`). Pesos del modelo: de sus autores; **uso no comercial y con crédito**; se descargan aparte. *Weights: by their authors; **non-commercial use with credit**; downloaded separately.* |

Los modelos se convirtieron a formato ONNX para que funcionen sin PyTorch. La conversión no cambia lo que el modelo aprendió. *The models were converted to ONNX format to run without PyTorch; the conversion does not change what the model learned.*

## Programas y bibliotecas / Software and libraries

| Componente / Component | Licencia / License | Archivo / File |
|---|---|---|
| **JUCE 9** (Raw Material Software / JUCE) | AGPLv3 (usado bajo AGPLv3 / used under AGPLv3) | `JUCE-LICENSE.md`, `AGPL-3.0.txt` |
| **VST 3 SDK** — Steinberg Media Technologies GmbH | MIT | `VST3_SDK-MIT.txt` |
| **Audio Unit SDK** — Apple Inc. | Apache 2.0 | `AudioUnitSDK-Apache-2.0.txt` |
| **ONNX Runtime** — Microsoft Corporation | MIT (+ avisos propios / own notices) | `onnxruntime-MIT.txt`, `onnxruntime-ThirdPartyNotices.txt` |
| **Python 3.11** — Python Software Foundation | PSF License | https://docs.python.org/3/license.html |
| **NumPy** | BSD-3-Clause (y otras / and others) | `numpy-LICENSE*.txt` |
| **SciPy** | BSD-3-Clause | `scipy-LICENSE.txt` |
| **python-soundfile** | BSD-3-Clause | `soundfile-LICENSE.txt` |
| **libsndfile** — Erik de Castro Lopo y colaboradores | LGPL 2.1 (biblioteca dinámica, reemplazable / dynamic library, replaceable) | `libsndfile-LGPL-2.1.txt` |
| **cffi** | MIT-0 | `cffi-LICENSE.txt` |
| **pycparser** | BSD-3-Clause | `pycparser-LICENSE.txt` |
| **protobuf** — Google | BSD-3-Clause | `protobuf-LICENSE.txt` |
| **flatbuffers** — Google | Apache 2.0 | https://www.apache.org/licenses/LICENSE-2.0 |
| **packaging** | Apache 2.0 o BSD-2-Clause | `packaging-LICENSE*.txt` |

## Marcas / Trademarks
VST es una marca registrada de Steinberg Media Technologies GmbH. Audio Units y macOS son marcas de Apple Inc. Ableton y Live son marcas de Ableton AG. FL Studio es marca de Image-Line Software. Su mención solo indica compatibilidad.

*VST is a registered trademark of Steinberg Media Technologies GmbH. Audio Units and macOS are trademarks of Apple Inc. Ableton and Live are trademarks of Ableton AG. FL Studio is a trademark of Image-Line Software. Mentions only indicate compatibility.*

## Código de DrumMirror / DrumMirror code
© 2026 TheDZ. Licencia GNU AGPL v3 (`licencias/AGPL-3.0.txt`). El código fuente está disponible en https://github.com/srdar0888-dz/DrumMirror.
