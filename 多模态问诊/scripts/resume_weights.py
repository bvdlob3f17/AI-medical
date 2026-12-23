"""Optional range-resume mirror. Only promote a successfully verified, pinned model."""

import concurrent.futures
import hashlib
import time

import httpx
from fetch_sft import ROOT, SHA

SIZE = 988097824
BLOCK = 8 * 1024**2
MIRROR = "https://www.modelscope.cn/models/Qwen/Qwen2.5-0.5B-Instruct/resolve/master/model.safetensors"
PART = ROOT / "model.part"


def part(i):
    start = i * BLOCK
    end = min(SIZE, start + BLOCK) - 1
    target = ROOT / f"{i}.chunk"
    if target.exists() and target.stat().st_size == end - start + 1:
        return target
    if PART.exists() and end < PART.stat().st_size:
        with PART.open("rb") as f:
            f.seek(start)
            target.write_bytes(f.read(BLOCK))
            return target
    for attempt in range(5):
        try:
            r = httpx.get(
                MIRROR, headers={"Range": f"bytes={start}-{end}"}, follow_redirects=True, timeout=80
            )
            if (
                r.status_code == 206
                and len(r.content) == end - start + 1
                and r.headers["content-range"].startswith(f"bytes {start}-{end}/")
            ):
                target.write_bytes(r.content)
                print(i, flush=True)
                return target
            print(i, r.status_code, len(r.content), flush=True)
        except httpx.HTTPError:
            pass
        time.sleep(attempt + 2)
    raise RuntimeError("Range failed " + str(i))


if __name__ == "__main__":
    ROOT.mkdir(exist_ok=True, parents=True)
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        chunks = list(pool.map(part, range((SIZE + BLOCK - 1) // BLOCK)))
    digest = hashlib.sha256()
    with PART.open("wb") as out:
        for p in chunks:
            data = p.read_bytes()
            digest.update(data)
            out.write(data)
    if digest.hexdigest() != SHA:
        raise RuntimeError("Model did not match the pinned SHA256")
    PART.replace(ROOT / "model.safetensors")
    for p in chunks:
        p.unlink()
    print("verified")
