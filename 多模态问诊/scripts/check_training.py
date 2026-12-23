"""Offline acceptance test. Supply the training Python and optionally the required device."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
trainer = Path(sys.argv[1]).resolve()
device = sys.argv[2] if len(sys.argv) > 2 else None
assert trainer.is_file()
for mode in ["pretrain", "sft", "grpo"]:
    with tempfile.TemporaryDirectory(dir=root / "var") as folder:
        for action in ["train", "infer"]:
            job = {
                "task": action,
                "system": "你是健康科普助手",
                "params": {
                    "mode": mode,
                    "epochs": 1,
                    "lr": 0.0002,
                    "rank": 4,
                    "groupSize": 3,
                    "tokens": 12,
                },
                "data": [
                    ["怎样记录睡眠时间", "每天记录睡觉时间和起床时间。"],
                    ["就诊前需要准备什么资料", "可以带上就诊的检查报告。"],
                ],
            }
            env = {
                k: v
                for k, v in os.environ.items()
                if k.upper()
                in (
                    "SYSTEMROOT",
                    "PATH",
                    "USERPROFILE",
                    "TEMP",
                    "TMP",
                    "LOCALAPPDATA",
                    "APPDATA",
                    "USER",
                    "USERNAME",
                    "WINDIR",
                    "SYSTEMDRIVE",
                    "HOME",
                )
            }
            env.update(
                PYTHONIOENCODING="utf-8",
                HF_HUB_OFFLINE="1",
                USE_TF="0",
                USE_FLAX="0",
                OMP_NUM_THREADS="4",
            )
            run = subprocess.run(
                [str(trainer), str(root / "scripts" / "sft_worker.py"), folder],
                check=False,
                input=json.dumps(job) + "\n",
                capture_output=True,
                encoding="utf-8",
                timeout=350,
                env=env,
            )
            if run.returncode:
                raise RuntimeError(mode + " " + action + " " + run.stderr[:3500] + run.stderr[-750:])
            result = json.loads(run.stdout.splitlines()[-1])
            assert not device or result["device"] == device, result["device"]
            if action == "train":
                assert result["effective"] > 0 and result["parameters"] > 0
                assert (Path(folder) / "adapter_model.safetensors").is_file()
            else:
                assert len(result["texts"]) == 2 and any(t.strip() for t in result["texts"])
            print("PASS", mode, action, result["device"], flush=True)
