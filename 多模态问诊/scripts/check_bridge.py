"""Run against the isolated local pair with a synthetic consultation, no cloud model."""

import statistics
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = "http://127.0.0.1:18017/"
SYMPTOM = "咳嗽应该挂什么科"


def elapsed(start):
    return round((time.perf_counter() - start) * 1000)


with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1366, "height": 850})
    page.set_default_timeout(8000)
    errors, requests, durations = [], [], []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.on("request", lambda req: requests.append(req.url))
    page.goto(URL, wait_until="networkidle")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def screen(name):
        page.screenshot(path=str(ROOT / f"var/{name}.png"))
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")

    field = page.get_by_label("输入健康问题")
    nav = page.locator("header nav button")
    expect(nav).to_have_text(["智能问诊", "问诊记录"])
    dept = page.locator(".guide-dept strong")
    for i in range(12):
        if i:
            click("新问诊")
        field.fill(SYMPTOM)
        click("发送")
        if not i:
            click("同意，仅本地发送")
        expect(page.get_by_label("选科描述")).to_have_value(SYMPTOM)
        if not i:
            assert not any("/guide" in r or "/triage" in r for r in requests)
            screen("bridge-review")
        start = time.perf_counter()
        click("同意并查看科室")
        dept.wait_for()
        durations.append(elapsed(start))
        expect(dept).to_have_text("呼吸内科")
        if not i:
            screen("bridge-desktop")
    print("Quick selection ms", durations, "median", statistics.median(durations), flush=True)
    page.set_viewport_size({"width": 390, "height": 844})
    expect(nav).to_have_text(["智能问诊", "问诊记录"])
    click("修改描述")
    page.get_by_label("选科描述").fill("还不知道")
    click("同意并重新选科")
    expect(page.locator(".route-card")).to_contain_text("还无法判断")
    click("修改描述")
    page.get_by_label("选科描述").fill("咳嗽三天")
    page.route("**/guide", lambda route: route.abort(), times=1)
    click("同意并重新选科")
    expect(page.get_by_role("alert")).to_be_visible()
    expect(page.get_by_label("选科描述")).to_have_value("咳嗽三天")
    click("同意并重新选科")
    expect(dept).to_have_text("呼吸内科")
    click("没有")
    expect(page.locator(".route-card")).to_contain_text("1 次补充")
    screen("bridge-mobile")
    field.fill("未发送的草稿")
    click("保存并打开完整导诊")
    expect(page.get_by_role("alert")).to_contain_text("未发送")
    field.fill("")
    assert not any(r.endswith("/triage") for r in requests)
    start = time.perf_counter()
    click("保存并打开完整导诊")
    page.get_by_test_id("book-dept-呼吸内科").wait_for()
    print("Full handoff visible ms", elapsed(start), flush=True)
    assert len(page.context.pages) == 1 and "#" not in page.url
    expect(page.get_by_test_id("chat-list")).to_contain_text("咳嗽三天")
    expect(page.get_by_test_id("chat-list")).to_contain_text("流涕：没有")
    expect(page.get_by_test_id("chat-list")).not_to_contain_text(SYMPTOM)
    screen("bridge-continuation")
    page.reload()
    expect(page.get_by_test_id("received")).to_be_visible()
    assert not any("/lbs" in r or "OperationsHubView" in r for r in requests)
    page.get_by_test_id("ans-no").click()
    expect(page.get_by_test_id("question-card")).to_have_count(0)
    page.get_by_role("link", name="返回原问诊").click()
    expect(dept).to_have_text("呼吸内科")
    expect(page.locator(".mine")).to_contain_text(SYMPTOM)
    assert "#" not in page.url
    click("更新科室")
    expect(page.locator(".guide-sync")).to_contain_text("已更新")
    click("继续完整导诊")
    expect(page.get_by_test_id("received")).to_be_visible()
    assert len([r for r in requests if r.endswith("/triage")]) == 1
    page.go_back()
    expect(dept).to_have_text("呼吸内科")
    field.fill("再补充一句")
    click("发送")
    click("同意，仅本地发送")
    expect(page.locator(".reply")).to_have_count(2)
    click("查看这次导诊")
    expect(page.get_by_test_id("received")).to_be_visible()
    page.get_by_role("link", name="返回原问诊").click()
    expect(page.locator(".reply")).to_have_count(2)
    field.fill("突然胸痛，该挂哪个科")
    click("发送")
    click("同意，仅本地发送")
    expect(page.locator(".urgent")).to_contain_text("120")
    expect(page.locator(".route-card")).to_have_count(0)
    assert not errors, errors
    print("Consent, edit, retry, handoff, back, emergency passed")
    page.context.close()
    # 每次使用新浏览器上下文，计时包含两次自动点击、跨页、读取和绘制。
    full = []
    for i in range(5):
        page = browser.new_page(viewport={"width": 1366, "height": 850})
        page.set_default_timeout(8000)
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.goto(URL, wait_until="networkidle")
        page.get_by_label("输入健康问题").fill(SYMPTOM)
        click("发送")
        click("同意，仅本地发送")
        page.get_by_label("选科描述").wait_for()
        start = time.perf_counter()
        click("同意并查看科室")
        page.locator(".guide-dept strong").wait_for()
        click("保存并打开完整导诊")
        page.get_by_test_id("book-dept-呼吸内科").wait_for()
        full.append(elapsed(start))
        if not i:
            screen("bridge-full")
        page.context.close()
    assert not errors, errors
    print("Desktop full path ms", full, "median", statistics.median(full))
    browser.close()
