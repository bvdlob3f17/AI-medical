"""Validate the catalog, assets and retrieval regression cases. No remote calls."""

import argparse
import json
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend import consult, knowledge


def evaluate(text, previous=""):
    if consult.emergency(text):
        return None
    return knowledge.rank(text, [{"text": previous}] if previous else [])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--query")
    parser.add_argument("--previous", default="")
    args = parser.parse_args()
    data = knowledge.load()
    print("Policy", data.policy)
    if data.policy.requested > data.policy.minimum:
        raise SystemExit("Explicit threshold must not exceed automatic threshold")
    failures = 0
    for t in data.topics:
        if not t.enabled:
            print(t.base(), "disabled")
            continue
        if not knowledge.active(t):
            print(t.base(), "expired or missing files")
            failures += 1
            continue
        with Image.open(knowledge.ROOT / (t.base() + ".png"), formats=["PNG"]) as im:
            im.verify()
        with (knowledge.ROOT / (t.base() + ".webm")).open("rb") as stream:
            if stream.read(4) != bytes.fromhex("1a45dfa3"):
                raise SystemExit("Not a WebM container: " + t.base())
        print(t.base(), t.title, t.reviewBy)
    cases = json.loads((knowledge.ROOT / "cases.json").read_text(encoding="utf8"))
    failed = 0
    for prompt, prior, expected in cases:
        match = evaluate(prompt, prior)
        actual = (match[0].id + ("/video" if match[2] else "/image")) if match else None
        if actual != expected:
            print("MISMATCH", prompt, "expected", expected, "got", actual)
            failed += 1
    print(len(cases) - failed, "/", len(cases), "retrieval regression cases passed")
    if args.query:
        match = evaluate(args.query, args.previous)
        print((match[0].base(), match[1], "video" if match[2] else "image") if match else "No card")
    if failed or failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
