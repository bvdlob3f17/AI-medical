"""Rebuild public fixtures from the repository's reviewed topics and one synthetic case.

Run with the triage environment. No HTTP, patient database, uploads or model calls.
"""
import json
import os
import shutil
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
CONSULT = ROOT / "多模态问诊"
OUT = ROOT / "docs"
ASSETS = OUT / "assets"
CASE = "咳嗽三天"
TOPICS = ("cough", "report", "pressure", "sleep")
SCREENS = ("maas-gallery", "maas-inference", "maas-training", "ops-eval", "ops-security")
os.environ.pop("MAAS_HOME", None)
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
sys.path.insert(0, str(ROOT / "智慧导诊" / "backend"))
from app.api.guide import GuideIn, evaluate  # noqa: E402


def guide(answers):
    result = evaluate(GuideIn(text=CASE, answers=answers))[0]
    if result.emergency or not result.department:
        raise ValueError("Review changes to the demo case before publishing.")
    node = {"department": result.department, "signals": result.signals}
    if result.question:
        node["question"] = result.question.text
        node["next"] = {
            answer: guide(answers + [{"symptom_id": result.question.symptom_id, "answer": answer}])
            for answer in ("yes", "no", "unknown")
        }
    return node


def build():
    catalog = json.loads((CONSULT / "knowledge/catalog.json").read_text(encoding="utf8"))
    topics = {}
    assets = [CONSULT / "frontend/public" / name for name in ("mark.svg", "ribbon.svg", "xiaozhi.png")]
    assets.extend(CONSULT / "docs" / (name + ".png") for name in SCREENS)
    for name in TOPICS:
        item = next(t for t in catalog["topics"] if t["id"] == name)
        if (not item["enabled"] or date.fromisoformat(item["reviewBy"]) < date.today()
                or urlsplit(item["url"]).scheme != "https"):
            raise ValueError("Review topic " + name)
        topics[name] = {k: item[k] for k in ("title", "source", "url", "revision", "steps", "reviewBy")}
        for ext in ("png", "webm"):
            assets.append(CONSULT / "knowledge" / f"{name}-v{item['revision']}.{ext}")
    payload = {"caseText": CASE, "guide": guide([]), "topics": topics}
    ASSETS.mkdir(exist_ok=True, parents=True)
    for file in assets:
        if file.is_symlink() or not file.is_file():
            raise ValueError(file.name)
        shutil.copyfile(file, ASSETS / file.name)
    extra = {p.name for p in ASSETS.iterdir()} - {file.name for file in assets}
    if extra:
        raise ValueError("Unreviewed public assets " + ", ".join(extra))
    data = json.dumps(payload, ensure_ascii=False, indent=2)
    (OUT / "fixtures.js").write_text("const demoData = " + data + ";\n", encoding="utf8", newline="\n")
    (OUT / ".nojekyll").touch()
    print("Public demo generated", len(assets), "assets", len(topics), "topics")


if __name__ == "__main__":
    build()
