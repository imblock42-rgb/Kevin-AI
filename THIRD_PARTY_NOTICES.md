# Third-party notices

Kevin bundles the following third-party software components. Full license texts are
provided in `licenses/`; the app's **Settings → Licenses and open source**
window displays these notices. Package versions below document the current
release environment; see `requirements.txt` for the direct dependencies.

| Component | License | License text |
| --- | --- | --- |
| Piper TTS 1.9.0 | GPL-3.0-or-later | `licenses/piper_tts.txt` |
| Piper g2pW-derived component | Apache-2.0 | `licenses/piper_g2pw_apache2.txt` |
| Piper Hebrew rules | MIT | `licenses/piper_hebrew.txt` |
| Piper Lithuanian rules | CC-BY-4.0 | `licenses/piper_lithuanian.txt` |
| Piper multilingual rules and incorporated notices | GPL-3.0-or-later and third-party terms | `licenses/piper_rules.txt` |
| ONNX Runtime 1.32.0 | MIT | `licenses/onnxruntime.txt` |
| ONNX Runtime third-party components | Multiple | `licenses/onnxruntime_third_party_notices.txt` |
| pathvalidate 3.3.1 | MIT | `licenses/pathvalidate.txt` |
| protobuf 7.36.2 | BSD-3-Clause | `licenses/protobuf.txt` |
| FlatBuffers 25.12.19 | Apache-2.0 | `licenses/flatbuffers.txt` |
| CustomTkinter 6.0.0 | CC0-1.0 | `licenses/customtkinter.txt` |
| NumPy | BSD-3-Clause | `licenses/numpy.txt` |
| SciPy | BSD-3-Clause | `licenses/scipy.txt` |
| pyttsx3 | MPL-2.0 | `licenses/pyttsx3.txt` |
| pywin32 | PSF / pywin32 license | `licenses/pywin32.txt` |
| psutil | BSD-3-Clause | `licenses/psutil.txt` |
| PyAutoGUI | BSD-3-Clause | `licenses/pyautogui.txt` |
| Pyperclip | BSD-3-Clause | `licenses/pyperclip.txt` |
| SpeechRecognition | BSD-3-Clause | `licenses/SpeechRecognition.txt` |
| sounddevice | MIT | `licenses/sounddevice.txt` |

Kevin's own source code is licensed under GNU GPL version 3 or (at your option)
any later version. The GPL text is in `LICENSE`.

## Piper voice model

The application downloads `ru_RU-denis-medium` at first launch from the
`rhasspy/piper-voices` Hugging Face repository. The model, its matching
configuration and `MODEL_CARD` are revision-pinned and SHA-256 verified before
installation. The model card identifies the training dataset as CC0. Piper's
upstream documentation cautions that this does not establish a license for
trained model weights and that their legal status is unsettled. Kevin does not
bundle or redistribute these weights. Review the current model card and obtain
legal advice before commercial use.

Sources:

- Piper: https://github.com/OHF-Voice/piper1-gpl
- Piper voices: https://huggingface.co/rhasspy/piper-voices
- ONNX Runtime: https://github.com/microsoft/onnxruntime
- FlatBuffers: https://github.com/google/flatbuffers
- NumPy: https://github.com/numpy/numpy
- SciPy: https://github.com/scipy/scipy
