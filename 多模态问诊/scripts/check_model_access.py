"""Run with start.ps1 -TestPair. Uses one isolated loopback Chat server and synthetic input."""

import runpy
import sys
import threading
import uuid
from http.server import ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
test_host = "http://127.0.0.1:18017"
model = "e2e-" + uuid.uuid4().hex[:10]
server = ThreadingHTTPServer(("127.0.0.1", 1234), runpy.run_path("tests/test_gateway.py")["Upstream"])
threading.Thread(target=server.serve_forever, daemon=True).start()
try:
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch()
        page = browser.new_page(viewport={"width": 1460, "height": 930})
        page.set_default_timeout(12000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())

        def click(name, parent=page):
            parent.get_by_role("button", name=name, exact=True).first.click()

        page.goto(test_host + "/admin.html#模型广场", wait_until="networkidle")
        page.get_by_label("管理凭证").fill(Path("var/consult-test-maas/admin.key").read_text().strip())
        click("登录")
        click("自主接入模型")
        modal = page.locator("dialog[open]")
        modal.get_by_label("模型名称").fill(model)
        click("LM Studio")
        modal.get_by_label("上游凭证").fill("fixture-only")
        click("保存模型")
        card = page.locator(".gallery .model").filter(has_text=model)
        click("启用", card)
        expect(card).to_contain_text("已启用")
        click("发布管理", card)
        modal.get_by_label("开放 API").check()
        with page.expect_response("**/api/maas/routes") as response:
            click("确认更新")
        assert response.value.ok
        mid = response.value.json()["model"]
        click("体验", card)
        page.get_by_placeholder("输入测试内容", exact=False).fill("虚构测试")
        click("发送")
        expect(page.locator(".conversation .assistant")).to_contain_text("连接成功")
        click("API Key 管理", page.locator(".nav"))
        click("创建 API Key")
        modal.get_by_label("密钥名称").fill(model)
        modal.get_by_label(model).check()
        click("确认创建")
        expect(modal.locator("code")).to_be_visible()
        headers = {"Authorization": "Bearer " + modal.locator("code").inner_text()}
        click("关闭窗口")
        expect(page.locator("dialog code")).to_have_count(0)
        payload = {"model": mid, "messages": [{"role": "user", "content": "虚构测试"}]}
        answer = page.request.post(test_host + "/v1/chat/completions", data=payload, headers=headers)
        assert answer.ok and answer.json()["choices"][0]["message"]["content"] == "连接成功"
        row = page.locator("tbody tr").filter(has_text=model)
        click("撤销", row)
        expect(row).to_contain_text("已撤销")
        assert page.request.post(
            test_host + "/v1/chat/completions", data=payload, headers=headers
        ).status in (401, 403)
        stats = page.request.get(test_host + "/api/maas/console").json()
        assert sum(u["model"] == mid and u["status"] == "ok" for u in stats["usage"]) >= 3

        def ops(path, data):
            resp = page.request.post(
                test_host + "/api/maas/" + path, data=data, headers={"X-Zhiwen": "1"}
            )
            assert resp.ok, (path, resp.status)
            return resp.json()

        ds = ops(
            "datasets",
            {
                "name": model,
                "synthetic": True,
                "rows": [[model + "虚构问题" + str(i), "连接成功"] for i in range(5)],
            },
        )
        job = ops("jobs", {"task": "eval", "dataset": ds["id"], "name": model, "model": mid})
        for _ in range(150):
            result = page.request.get(test_host + "/api/maas/jobs/" + job["id"]).json()
            if result["status"] not in ("queued", "running"):
                break
            page.wait_for_timeout(200)
        assert result["status"] == "done" and result["accuracy"] == 1
        ops(
            "routes",
            {"model": mid, "targets": ["consult", "triage"], "evaluation": job["id"], "confirm": True},
        )

        def visible():
            return any(
                m["id"] == mid
                for m in page.request.get(test_host + "/api/v1/bootstrap").json()["models"]
            )

        assert visible()
        guide = "http://127.0.0.1:18000/api/admin/settings/llm"
        cfg = page.request.get(guide).json()
        assert cfg["model"] == mid and cfg["source"] == "maas"
        verified = page.request.post(guide + "/test").json()
        assert verified["ok"] and verified["reply_preview"] == "连接成功"
        assert any(
            u["model"] == mid and u["caller"] == "triage"
            for u in page.request.get(test_host + "/api/maas/console").json()["usage"]
        )
        ops("routes", {"model": mid, "targets": []})
        assert not visible() and page.request.get(guide).json()["source"] == "maas_offline"
        print("PASS · evaluation / patient catalog / live triage round trip / withdrawal")
        click("模型广场", page.locator(".topNav"))
        click("删除", card)
        expect(card).to_have_count(0)
        click("退出登录")
        assert not errors, errors
        browser.close()
        print("PASS · model registration / publish / streaming / key lifecycle / usage / removal")
finally:
    server.shutdown()
    server.server_close()
