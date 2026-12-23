from pathlib import Path

from playwright.sync_api import expect, sync_playwright

with sync_playwright() as runtime:
    browser = runtime.chromium.launch()
    page = browser.new_page(viewport={"width": 1512, "height": 970})
    page.set_default_timeout(7000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto("http://127.0.0.1:18017/admin.html", wait_until="networkidle")
    page.get_by_label("管理凭证").fill(Path("var/consult-test-maas/admin.key").read_text().strip())

    def click(name):
        page.get_by_role("button", name=name, exact=True).first.click()

    click("登录")
    page.wait_for_selector(".metrics")
    groups = {
        "模型广场": ["模型广场"],
        "模型服务": ["实时推理", "批量推理", "模型体验", "API Key 管理", "用量统计", "账户服务"],
        "模型训练与托管": [
            "零代码精调",
            "自有模型托管",
            "我的模型",
            "数据清洗与增强",
            "数据集",
            "问答对抽取",
            "Prompt 工程",
            "模型评测",
        ],
    }
    for width in (1512, 390):
        page.set_viewport_size({"width": width, "height": 970})
        for group, items in groups.items():
            page.locator(".topNav").get_by_role("button", name=group, exact=True).click()
            for n in items:
                if width < 900:
                    click("打开菜单")
                page.locator(".nav").get_by_role("button", name=n, exact=True).click()
                page.wait_for_timeout(200)
                if page.evaluate("document.documentElement.scrollWidth>window.innerWidth"):
                    errors.append(str(width) + n + " overflow")
                if n in ("模型广场", "实时推理", "零代码精调", "模型评测"):
                    page.screenshot(path="var/" + str(width) + n + ".png")
                print(width, n, flush=True)
                if n == "模型广场":
                    click("自主接入模型")
                    click("Ollama")
                    expect(page.get_by_label("服务地址", exact=False)).to_have_value(
                        "http://127.0.0.1:11434/v1"
                    )
                    click("关闭窗口")
                if n == "零代码精调":
                    click("全部参数")
                    expect(page.get_by_text("LoRA 秩")).to_be_visible()
                if n == "问答对抽取":
                    page.locator("textarea").first.fill("问：测试内容 答：这是虚构样本")
                    click("本地格式抽取")
                    expect(page.locator("textarea").last).to_have_value("测试内容\t这是虚构样本")
    click("退出登录")
    assert not errors, errors
    browser.close()
