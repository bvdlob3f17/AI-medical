"""Create the two-project source package from an explicit allowlist, with a checksum."""

import hashlib
import json
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

VERSION = "1.1.1"
root = Path(__file__).resolve().parents[1]
guide = root.parent / "智慧导诊"
base_files = (
    "README.md",
    ".gitignore",
    ".env.example",
    ".dockerignore",
    "Dockerfile",
    "compose.yaml",
    "providers.example.json",
    "pyproject.toml",
    "uv.lock",
    "start.ps1",
    "stop.ps1",
    "frontend/package.json",
    "frontend/package-lock.json",
    "frontend/admin.html",
    "frontend/index.html",
    "frontend/vite.config.ts",
    "frontend/tsconfig.json",
)
project_globs = (
    "frontend/src/**/*",
    "frontend/public/**/*",
    "backend/*.py",
    "tests/*.py",
    "scripts/*.py",
    "deploy/*.conf",
    "deploy/*.md",
    "docs/*.md",
    "docs/*.png",
    "docs/openapi.json",
    "docs/pilot-results.json",
    "knowledge/*.json",
    "knowledge/*.png",
    "knowledge/*.webm",
)
guide_globs = (
    "backend/app/**/*.py",
    "backend/tests/**/*.py",
    "backend/requirements.txt",
    "backend/requirements.windows.lock.txt",
    "frontend/src/**/*.tsx",
    "frontend/src/**/*.ts",
    "frontend/src/**/*.css",
    "frontend/package.json",
    "frontend/package-lock.json",
    "frontend/tsconfig.json",
    "frontend/index.html",
    "frontend/vite.config.ts",
)


def sources(base, globs):
    return {f for pattern in globs for f in base.glob(pattern) if f.is_file()}


def main():
    files = {root / n for n in base_files} | sources(root, project_globs)
    siblings = sources(guide, guide_globs)
    assert len(siblings) > 75
    assert (guide / "backend/app/core/maas.py") in siblings
    allfiles = {p.resolve() for p in files | siblings}
    for p in files | siblings:
        assert p.is_file() and not p.is_symlink()
        assert p.resolve().is_relative_to(root if p in files else guide)
        assert p.name not in (".env", "providers.json") and p.suffix not in (
            ".log",
            ".db",
            ".sqlite",
            ".pid",
            ".pem",
            ".key",
            ".ticket",
            ".part",
        ), p
        if p.suffix == ".md":
            for link in re.findall(r"\]\(([^)]+)\)", p.read_text(encoding="utf-8")):
                if not link.startswith("http"):
                    assert (p.parent / link).resolve() in allfiles, (p, link)
        if p.name == ".env.example":
            for line in p.read_text(encoding="utf8").splitlines():
                if re.match(r"^\w*(KEY|PASSWORD)\s*=", line):
                    assert not line.split("=", 1)[-1].strip()
        if p.suffix.lower() in (".py", ".ps1", ".ts", ".tsx", ".txt", ".json", ".md", ".toml", ".lock"):
            source = p.read_text(encoding="utf8")
            assert not re.search(
                r'(?i)(?:(?:sk|zw)-[a-z0-9_-]{32,}|[0-9a-f]{32}\.[A-Za-z0-9]{12,}|(?:api_key|password)\s*=\s*["\x27][\w-]{22,}["\x27])',
                source,
            ), p
    assert (
        json.loads((root / "docs/openapi.json").read_text(encoding="utf8"))["info"]["version"] == VERSION
    )
    assert json.loads((root / "frontend/package.json").read_text(encoding="utf8"))["version"] == VERSION
    out = root / "release" / f"zhiwen-maas-{VERSION}.zip"
    out.parent.mkdir(exist_ok=True)
    manifest = {"多模态问诊/" + f.relative_to(root).as_posix(): f for f in files}
    manifest.update({"智慧导诊/" + f.relative_to(guide).as_posix(): f for f in siblings})
    with ZipFile(out, "w", compression=ZIP_DEFLATED) as z:
        for path, f in sorted(manifest.items()):
            z.write(f, path)
    with ZipFile(out) as z:
        assert set(z.namelist()) == set(manifest)
        assert z.testzip() is None
        assert all(z.read(n) == f.read_bytes() for n, f in manifest.items())
    print(len(manifest), "files", out.stat().st_size, "bytes")
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    out.with_suffix(".zip.sha256").write_text(digest + "  " + out.name + "\n", encoding="ascii")
    print(out.name, digest)


if __name__ == "__main__":
    main()
