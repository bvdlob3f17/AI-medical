"""Windows / Docker Desktop TLS contract test with disposable PostgreSQL, no public ports."""

import ipaddress
import secrets
import ssl
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

import httpx
from check_pilot import checked, disposable_env
from pilot import ROOT, boot, start, stop, validate

BASE = "https://127.0.0.1:19443"
GUIDE = "https://127.0.0.1:8443"


def edge(tmp):
    (tmp / "openssl.cnf").write_text("[req]\ndistinguished_name=dn\n[dn]\n", encoding="ascii")
    subprocess.run(
        [
            "openssl",
            "req",
            "-config",
            "openssl.cnf",
            "-new",
            "-newkey",
            "rsa:2048",
            "-x509",
            "-nodes",
            "-subj",
            "/CN=127.0.0.1",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
            "-days",
            "1",
            "-keyout",
            "server.key",
            "-out",
            "fullchain.pem",
        ],
        cwd=tmp,
        check=True,
        stderr=subprocess.PIPE,
    )
    # Only port mappings change for the container network. Do not mount MAAS_HOME.
    config = (ROOT / "deploy/pilot.conf").read_text(encoding="utf8")
    answers = subprocess.check_output(
        ["docker", "run", "--rm", "nginx:stable-alpine", "nslookup", "-type=A", "host.docker.internal"],
        text=True,
    )
    host = ipaddress.IPv4Address(answers.split("Address:")[-1].strip().split()[0])
    if not host.is_private:
        raise RuntimeError("Docker Desktop private IPv4 address required")
    config = config.replace("server 127.0.0.1:", f"server {host}:")
    config = config.replace("listen 127.0.0.1:", "listen ").replace("example.invalid", "127.0.0.1")
    (tmp / "edge.conf").write_text(config, encoding="utf8")
    return subprocess.check_output(
        [
            "docker",
            "run",
            "--rm",
            "-d",
            "-p",
            "127.0.0.1:19443:443",
            "-p",
            "127.0.0.1:8443:8443",
            "-p",
            "127.0.0.1:19217:19217",
            "-p",
            "127.0.0.1:19218:19218",
            "-v",
            f"{tmp}:/etc/nginx/tls:ro",
            "-v",
            f"{tmp / 'edge.conf'}:/etc/nginx/conf.d/default.conf:ro",
            "nginx:stable-alpine",
        ],
        text=True,
    ).strip()


def browser_handoff():
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--host-resolver-rules=MAP 127.0.0.1:443 127.0.0.1:19443"])
        page = browser.new_page(ignore_https_errors=True)
        page.set_default_timeout(9000)

        def click(label):
            page.get_by_role("button", name=label, exact=True).click()

        page.goto(BASE)
        question = "咳嗽应该挂什么科"
        page.get_by_label("输入健康问题").fill(question)
        click("发送")
        click("刷新模型列表")
        expect(page.get_by_role("status").filter(has_text="列表已更新")).to_be_visible()
        click("同意，仅本地发送")
        click("同意并查看科室")
        click("保存并打开完整导诊")
        expect(page.get_by_test_id("received")).to_be_visible()
        back = page.get_by_role("link", name="返回原问诊")
        assert back.get_attribute("href").startswith("https://127.0.0.1/#resume=")
        back.click()
        expect(page.locator(".mine")).to_contain_text(question)
        browser.close()
        print("HTTPS browser model refresh and return to original chat OK", flush=True)


def exercise(c, processes):
    for _ in range(30):
        try:
            if c.get(BASE + "/api/v1/ready").status_code == 200:
                break
        except httpx.HTTPError:
            pass
        time.sleep(0.3)
    else:
        raise RuntimeError("TLS readiness failed")
    assert c.get(BASE + "/").status_code == c.get(GUIDE + "/").status_code == 200
    for path in ("/api/maas/state", "/admin.html", "/api/v1/metrics", "/v1/chat/completions"):
        assert c.get(BASE + path).status_code == 404
    for path in ("/api/admin/audit", "/api/triage/handoffs", "/api/metrics"):
        assert c.get(GUIDE + path).status_code == 404
    r = c.get(BASE + "/api/v1/bootstrap")
    assert checked(r)["triage"] == GUIDE
    assert "Secure" in r.headers["set-cookie"]
    path = BASE + "/api/v1/chats/" + str(uuid.uuid4())
    data = {
        "text": "咳嗽挂什么科",
        "request_id": str(uuid.uuid4()),
        "version": 0,
        "consent": True,
        "sources": ["text"],
    }
    response = c.post(path + "/turns", json=data, headers={"Accept": "text/event-stream"})
    assert "event: done" in response.text and "event: error" not in response.text
    body = {"version": 1, "text": data["text"], "share_consent": True}
    r = c.post(path + "/guide", json=body)
    preview = checked(r)
    body["version"] = preview["version"]
    link = checked(c.post(path + "/triage", json=body))["link"]
    assert link.startswith(GUIDE + "/#consult=")
    other = GUIDE + "/api/triage/sessions/" + link.split("=")[1]
    checked(c.get(other))
    print("TLS, secure cookies, paired guide handoff, SSE and management isolation OK", flush=True)
    browser_handoff()
    for p in processes[:2]:
        stop(p)
    for _ in range(4):
        checked(c.get(path))
        checked(c.get(other))
    print("NGINX failover reads on surviving nodes OK", flush=True)


def main():
    env = disposable_env()
    processes = []
    container = None
    with tempfile.TemporaryDirectory() as tmp:
        tls = Path(tmp) / "tls"
        tls.mkdir()
        env.update(
            MAAS_HOME=str(Path(tmp) / "state"),
            PILOT_METRICS_TOKEN=secrets.token_urlsafe(40),
            CONSULT_HOSTS="127.0.0.1,localhost",
            TRIAGE_WEB_URL=GUIDE,
            LLM_API_KEY="",
            LLM_MODEL="",
            LLM_API_BASE="",
        )
        validate(env)
        try:
            with httpx.Client(timeout=2, trust_env=False) as client:
                for i in range(4):
                    processes.append(start(i, env))
                    boot(i, processes[i], client)
            container = edge(tls)
            ctx = ssl.create_default_context(cafile=str(tls / "fullchain.pem"))
            with httpx.Client(timeout=12, verify=ctx, trust_env=False, headers={"X-Zhiwen": "1"}) as c:
                exercise(c, processes)
        finally:
            if container:
                subprocess.run(["docker", "stop", container], check=False)
            for p in reversed(processes):
                stop(p)


if __name__ == "__main__":
    main()
