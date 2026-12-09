"""Export a Dialog/UoM Sinhala voice to ONNX for OptiLearn's offline read-aloud.

    python scripts/export_sinhala_voice.py                 # M1 voice into models/tts
    python scripts/export_sinhala_voice.py --voice M2 --out D:/stage/models/tts

The voices are published by Dialog Axiata PLC and the Dialog - University of Moratuwa
Research Lab at huggingface.co/dialoglk (SinhalaVITS-TTS-F1, F2, M1, M2; MPL-2.0) as
Coqui TTS checkpoints. OptiLearn runs them with onnxruntime only, so this script:
  1. makes a separate Python environment with Coqui TTS (once, in --work),
  2. downloads the checkpoint from the dialoglk account,
  3. exports the generator to <out>/sinhala-dialog-<voice>/model.onnx (about 115 MB)
     with voice.json (token table and settings) and NOTICE.txt (source and licence),
  4. checks that the ONNX file speaks a test sentence.
Needs internet and about 4 GB of free disk for the work folder. Takes 5 to 15 minutes
the first time; later runs reuse the environment and download.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
VOICES = {"F1": "Nipunika", "F2": "Sanuki", "M1": "Sanjaya", "M2": "Roshan"}
PACKAGES = [
    ["torch", "torchaudio", "torchcodec", "--index-url", "https://download.pytorch.org/whl/cpu"],
    ["coqui-tts==0.28.0", "six", "onnx", "onnxruntime", "huggingface_hub"],
]

# Runs inside the Coqui environment. Uses OptiLearn's own copy of the romanizer, so no
# Python code from the download is executed.
EXPORT = r'''
import json, sys
from pathlib import Path
import numpy as np
from huggingface_hub import snapshot_download, HfApi

app, repo, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
sys.path.insert(0, str(app / "app" / "services"))
from sinhala_romanizer import sinhala_to_roman

revision = HfApi().model_info(repo).sha
src = Path(snapshot_download(repo, revision=revision, allow_patterns=["*.pth", "*_config.json", "README.md"]))
from TTS.utils.synthesizer import Synthesizer
synth = Synthesizer(tts_checkpoint=str(next(src.glob("*.pth"))),
                    tts_config_path=str(next(src.glob("*_config.json"))), use_cuda=False)
model, tok = synth.tts_model, synth.tts_model.tokenizer
out.mkdir(parents=True, exist_ok=True)
model.export_onnx(output_path=str(out / "model.onnx"), verbose=False)
meta = {
    "source": f"https://huggingface.co/{repo}",
    "revision": revision,
    "license": "MPL-2.0",
    "char_to_id": {ch: tok.characters.char_to_id(ch) for ch in tok.characters.vocab},
    "blank_id": tok.characters.char_to_id(tok.characters.blank),
    "add_blank": bool(tok.add_blank),
    "sample_rate": synth.output_sample_rate,
    "noise_scale": float(model.inference_noise_scale),
    "length_scale": float(model.length_scale),
    "noise_scale_dp": float(model.inference_noise_scale_dp),
}
text = sinhala_to_roman("ශාක ආහාර නිපදවයි.").lower()
ids = [meta["char_to_id"][c] for c in text if c in meta["char_to_id"]]
blanked = [meta["blank_id"]] * (2 * len(ids) + 1); blanked[1::2] = ids
assert blanked == tok.text_to_ids(text), "token table does not match Coqui"
(out / "voice.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
(out / "NOTICE.txt").write_text(
    f"Sinhala voice from {meta['source']} (revision {revision}).\n"
    "Made by Dialog Axiata PLC and the Dialog - University of Moratuwa Research Lab.\n"
    "Licensed under the Mozilla Public License 2.0: https://mozilla.org/MPL/2.0/\n"
    "model.onnx is the voice's VITS generator exported to ONNX without changes to its weights.\n",
    encoding="utf-8")
import onnxruntime as ort
sess = ort.InferenceSession(str(out / "model.onnx"), providers=["CPUExecutionProvider"])
audio = sess.run(None, {"input": np.array([blanked], dtype=np.int64),
                        "input_lengths": np.array([len(blanked)], dtype=np.int64),
                        "scales": np.array([0.667, 1.0, 1.0], dtype=np.float32)})[0]
assert audio.size > meta["sample_rate"] // 2, "ONNX voice produced no audio"
print(f"exported {repo} -> {out} ({(out / 'model.onnx').stat().st_size / 1e6:.0f} MB)")
'''


def run(cmd: list, **kw) -> None:
    print("  >", " ".join(str(c) for c in cmd[:6]), "..." if len(cmd) > 6 else "")
    subprocess.run([str(c) for c in cmd], check=True, **kw)


def coqui_python(work: Path) -> Path:
    env_dir = work / "coqui-env"
    python = env_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    marker = env_dir / ".ready"
    if marker.exists():
        return python
    print("Creating the Coqui TTS environment (first run only)")
    run([sys.executable, "-m", "venv", env_dir])
    run([python, "-m", "pip", "install", "-q", "--upgrade", "pip"])
    for packages in PACKAGES:
        run([python, "-m", "pip", "install", "-q", *packages])
    marker.write_text("ok")
    return python


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--voice", default="M1", choices=sorted(VOICES), help="F1, F2, M1 (default) or M2")
    ap.add_argument("--out", default=str(APP / "models" / "tts"), help="folder that receives sinhala-dialog-<voice>")
    ap.add_argument("--work", default=str(Path.home() / ".cache" / "optilearn" / "voice-export"),
                    help="where the Coqui environment is kept")
    args = ap.parse_args()
    if sys.version_info[:2] not in ((3, 10), (3, 11), (3, 12)):
        sys.exit("Run this with Python 3.10 to 3.12 (Coqui TTS does not support this version).")

    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    python = coqui_python(work)
    out = Path(args.out) / f"sinhala-dialog-{args.voice.lower()}"
    env = {**os.environ, "PYTHONUTF8": "1", "HF_HUB_DISABLE_TELEMETRY": "1"}
    run([python, "-I", "-c", EXPORT, APP, f"dialoglk/SinhalaVITS-TTS-{args.voice}", out], env=env)


if __name__ == "__main__":
    main()
