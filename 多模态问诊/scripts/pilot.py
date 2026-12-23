"""Run one management node, one patient replica and two guide workers on loopback."""

import os
import signal
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT.parent / "智慧导诊/backend"
PORTS = (19017, 19018, 19117, 19118)


def validate(env):
    dbs = [make_url(env[name]) for name in ("CONSULT_DATABASE_URL", "DATABASE_URL")]
    if (
        any(db.drivername != "postgresql+psycopg" or not db.database for db in dbs)
        or dbs[0].database == dbs[1].database
    ):
        raise ValueError("Use two dedicated PostgreSQL databases")
    if not Path(env["MAAS_HOME"]).is_absolute() or len(env["PILOT_METRICS_TOKEN"]) < 32:
        raise ValueError("Require absolute MAAS_HOME and metrics secret >= 32 characters")
    origin = urlsplit(env["TRIAGE_WEB_URL"])
    hosts = env.get("CONSULT_HOSTS", "").split(",")
    if (
        origin.scheme != "https"
        or origin.port != 8443
        or origin.username is not None
        or origin.path not in ("", "/")
        or origin.query
        or origin.fragment
        or origin.hostname not in hosts
        or "127.0.0.1" not in hosts
        or "*" in hosts
    ):
        raise ValueError(
            "Set HTTPS guide origin :8443 and allow its hostname and 127.0.0.1 in CONSULT_HOSTS"
        )


def address(port):
    return f"http://127.0.0.1:{port}"


def start(index, env, ports=PORTS, test=False):
    guide = index % 2
    home = GUIDE if guide else ROOT
    exe = home / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    port = ports[index]
    conf = {
        **env,
        "SEED_DEMO": "false",
        "PILOT_REQUIRE_GATEWAY": "1",
        "PILOT_ROLE": "replica" if index >= 2 else "primary",
        "MAAS_PORT": str(ports[index - guide] if test or not guide else 19217),
        "TRIAGE_URL": address(ports[index - guide + 1] if test else 19218),
    }
    module = "app.main:app" if guide else "backend.main:app"
    return subprocess.Popen(
        [
            str(exe),
            "-m",
            "uvicorn",
            module,
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--no-access-log",
            "--timeout-keep-alive",
            "15",
            "--timeout-graceful-shutdown",
            "85",
        ],
        cwd=home,
        env=conf,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def boot(i, process, client, ports=PORTS):
    path = "/api/ready" if i % 2 else "/api/v1/ready"
    for _ in range(150):
        if process.poll() is not None:
            break
        try:
            if client.get(address(ports[i]) + path).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"Startup failed at port {ports[i]}")


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=90)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def main():
    env = os.environ.copy()
    validate(env)
    processes = []

    def shutdown(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, shutdown)
    with httpx.Client(timeout=2, trust_env=False) as client:
        try:
            for i in range(4):
                processes.append(start(i, env))
                boot(i, processes[i], client)
            print("Patient nodes ready. Configure NGINX with deploy/pilot.conf.", flush=True)
            next_start = [0.0] * 4
            failures = [0] * 4
            while True:
                time.sleep(2)
                for i, p in enumerate(processes):
                    now = time.monotonic()
                    if p.poll() is None:
                        if now > next_start[i] + 60:
                            failures[i] = 0
                    elif now >= next_start[i]:
                        failures[i] += 1
                        next_start[i] = now + min(60, 2 ** min(6, failures[i]))
                        print("Restarting", PORTS[i], flush=True)
                        processes[i] = start(i, env)
        except KeyboardInterrupt:
            pass
        finally:
            for p in reversed(processes):
                stop(p)


if __name__ == "__main__":
    main()
