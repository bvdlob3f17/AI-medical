"""Install the pinned public Mandarin recognizer, including its smoke-test WAV."""

import hashlib
import shutil
import tarfile
import urllib.request
from pathlib import Path

NAME = "sherpa-onnx-streaming-zipformer-zh-14M-2023-02-23"
SHA = "2cbd71b640d9c37d3784f29367333a4577b0398b62e9deeed418170b081cba8b"
URL = f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{NAME}.tar.bz2"
BASE = Path(__file__).resolve().parents[1] / "models"


def main():
    BASE.mkdir(exist_ok=True)
    archive = BASE / "asr.tar.bz2"
    if not archive.exists():
        print("Downloading Zipformer Mandarin (74 MB)")
        tmp = archive.with_suffix(".part")
        with urllib.request.urlopen(URL, timeout=120) as response, tmp.open("wb") as out:
            shutil.copyfileobj(response, out)
        tmp.replace(archive)
    with archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != SHA:
            raise SystemExit("Checksum mismatch. Remove models/asr.tar.bz2 and retry.")
    target = BASE / "zh"
    target.mkdir(exist_ok=True)
    with tarfile.open(archive) as model:
        for key in ["encoder", "decoder", "joiner", "tokens.txt", "test_wavs/0.wav", "README.md"]:
            filename = key if "." in key else f"{key}-epoch-99-avg-1.int8.onnx"
            path = target / Path(filename).name
            entry = model.getmember(f"{NAME}/{filename}")
            if path.exists() and path.stat().st_size == entry.size:
                continue
            with model.extractfile(entry) as source, path.open("wb") as dest:
                shutil.copyfileobj(source, dest)
    print("Zipformer Mandarin ready")


if __name__ == "__main__":
    main()
