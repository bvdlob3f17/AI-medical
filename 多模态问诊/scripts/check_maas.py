"""Exercise the integrated control plane with synthetic data only on the isolated test pair."""

import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
with sync_playwright() as runtime:
    browser = runtime.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 990})
    page.set_default_timeout(9000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("response", lambda r: print(r.status, r.url) if r.status >= 400 else None)
    page.goto("http://127.0.0.1:18017/admin.html", wait_until="networkidle")

    def capture(name):
        page.screenshot(path=str(ROOT / "var" / ("ops-" + name + ".png")))

    def click(name):
        page.get_by_role("button", name=name, exact=True).first.click()

    def tab(name):
        if not page.locator(".nav").get_by_role("button", name=name, exact=True).count():
            page.locator(".topNav").get_by_role("button", name="工作台", exact=True).click()
            if page.viewport_size["width"] < 900:
                click("打开菜单")
        page.locator(".nav").get_by_role("button", name=name, exact=True).click()

    def check():
        expect(page.locator("dialog[open]")).not_to_be_visible()

    audit = "http://127.0.0.1:18000/api/admin/audit"
    assert page.context.request.get(audit).status == 401
    capture("login")
    page.get_by_label("管理凭证").fill((ROOT / "var/consult-test-maas/admin.key").read_text().strip())
    click("登录")
    page.wait_for_selector(".metrics")
    page.wait_for_load_state("networkidle")
    assert page.context.request.get(audit).status == 200
    capture("home")
    tab("知识库")
    click("查看")
    capture("doc")
    click("关闭")
    click("检索测试")
    click("开始检索")
    expect(page.locator("article")).to_contain_text("看懂检验报告")
    click("关闭")
    tab("数据集")
    for name in ("路由训练", "独立评测"):
        click("创建数据集")
        click(name + "示例")
        page.locator("dialog[open]").get_by_label("确认只含虚构", exact=False).check()
        click("清洗并创建")
        check()
        page.wait_for_timeout(1050)
    tab("模型训练")
    click("创建训练任务")
    stamp = str(int(time.time()))
    page.get_by_label("任务名称").fill("知识路由 " + stamp)
    page.get_by_label("样本数据集").select_option(index=1)
    click("提交任务")
    check()
    line = page.get_by_role("row").filter(has_text=stamp)
    expect(line).to_contain_text("已完成")
    line.get_by_role("button", name="测评").click()
    page.get_by_label("任务名称").fill("独立集评测 " + stamp)
    click("提交任务")
    check()
    tab("模型评测")
    expect(line).to_contain_text("已完成")
    print(line.inner_text())
    line.get_by_role("button", name="详情").click()
    capture("eval")
    click("关闭")
    line.get_by_role("button", name="部署").click()
    click("确认发布服务")
    check()
    tab("模型与推理")
    click("推理体验")
    page.get_by_label("输入虚构测试问题").fill("如何看化验单的参考区间")
    click("运行推理")
    expect(page.locator("article")).to_contain_text("report")
    click("关闭")
    capture("models")
    tab("安全中心")
    capture("security")
    tab("成员与审计")
    tab("工作台")
    capture("workspace")
    page.set_viewport_size({"width": 390, "height": 844})
    for name in (
        "工作台",
        "知识库",
        "数据集",
        "模型与推理",
        "模型训练",
        "模型评测",
        "安全中心",
        "成员与审计",
    ):
        click("打开菜单")
        tab(name)
        if name == "知识库":
            capture("mobile")
        assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth"), name
    click("退出登录")
    expect(page.get_by_label("管理凭证")).to_be_visible()
    assert page.context.request.get(audit).status == 401
    assert not errors, errors
    browser.close()
    print("PASS · admin UI / KB search / train / evaluate / deploy / infer / mobile / logout")
