"""Download only the pinned Qwen model data and license. No remote Python."""

import hashlib
from pathlib import Path

import httpx

REV = "7ae557604adf67be50417f59c2c2f167def9a775"
SHA = "fdf756fa7fcbe7404d5c60e26bff1a0c8b8aa1f72ced49e7dd0210fe288fb7fe"
ROOT = Path(__file__).resolve().parents[1] / "var" / "qwen-base"


def fetch():
    ROOT.mkdir(parents=True, exist_ok=True)
    for name in [
        "LICENSE",
        "config.json",
        "generation_config.json",
        "tokenizer.json",
        "tokenizer_config.json",
        "model.safetensors",
    ]:
        target = ROOT / name
        if target.exists() and (
            name != "model.safetensors" or hashlib.sha256(target.read_bytes()).hexdigest() == SHA
        ):
            continue
        print(name, flush=True)
        part = target.with_suffix(".part")
        digest = hashlib.sha256()
        with httpx.stream(
            "GET",
            f"https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/resolve/{REV}/{name}",
            follow_redirects=True,
            timeout=100,
        ) as r:
            if r.status_code != 200:
                raise RuntimeError(f"Download failed ({r.status_code})")
            with part.open("wb") as out:
                for chunk in r.iter_bytes():
                    out.write(chunk)
                    digest.update(chunk)
        if name == "model.safetensors" and digest.hexdigest() != SHA:
            raise RuntimeError("Checksum mismatch")
        part.replace(target)


if __name__ == "__main__":
    fetch()
