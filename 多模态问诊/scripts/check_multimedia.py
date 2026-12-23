"""Isolated browser test. --live sends only the included synthetic teaching assets."""

import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--live", action="store_true")
args = parser.parse_args()
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1366, "height": 1060})
    page.set_default_timeout(14000)
    errors = []
    sends = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request",
        lambda r: (
            sends.append(len(r.post_data_json.get("frames", []))) if r.url.endswith("/turns") else None
        ),
    )
    page.goto("http://127.0.0.1:18017/", wait_until="networkidle")

    def click(label):
        page.get_by_role("button", name=label, exact=True).click()

    def send(prompt):
        page.get_by_label("输入健康问题").fill(prompt)
        click("发送")

    def capture(name):
        page.screenshot(path=str(ROOT / "var" / (name + ".png")))

    def check_video():
        video = page.locator(".learning video").last
        expect(video).to_be_visible()
        video.evaluate("async el=>{el.muted=true;await el.play()}")
        page.wait_for_function(
            "()=>Array.from(document.querySelectorAll('.learning video')).at(-1).currentTime>0.12"
        )
        video.evaluate("el=>el.pause()")

    capture("home-v3")
    for i, (asset, prompt, n) in enumerate(
        [
            ("report-v1.png", "请描述图中内容，教我看懂体检报告，给我图解", 1),
            ("pressure-v1.webm", "视频中如何在家测血压？给我视频", 4),
        ]
    ):
        click("图片与视频")
        page.locator("input[type=file]").set_input_files(ROOT / "knowledge" / asset)
        click("加入提问")
        send(prompt)
        expect(page.locator(".frame-strip img")).to_have_count(n)
        assert "智谱" not in page.locator("body").inner_text()
        assert len(sends) == (i if args.live else 0)
        if args.live:
            page.locator(".model-grid button").first.click()
            page.get_by_role("checkbox").check()
            model = page.locator(".model-grid button[aria-pressed=true] span").inner_text()
            capture("confirm-" + str(n))
            click("同意发送画面与文字")
            expect(page.locator(".mine .original")).to_have_count(i + 1)
            expect(page.locator(".reply")).to_have_count(i + 1, timeout=93000)
            response = page.evaluate("""async()=>{const info=await (await fetch('/api/v1/bootstrap')).json()
            return await (await fetch('/api/v1/chats/'+info.history[0].id)).json()}""")
            t = response["turns"][-1]
            print(model, t["engine"], t["answer"], t["resource"], flush=True)
            assert t["engine"] == "glm" and t["model"] == model
            assert sends[-1] == n and "frames" not in t and "media_digest" not in t
            assert t["resource"]["key"] == asset.split(".")[0]
            expect(page.locator(".reply>div>small").last).to_have_text("小知")
            expect(page.locator(".model")).to_contain_text(model)
            if i:
                check_video()
            else:
                expect(page.locator(".learning img")).to_be_visible()
                assert page.locator(".learning img").evaluate(
                    "async el=>{await el.decode();return el.naturalWidth>500}"
                )
            capture("live-" + str(n))
        else:
            click("关闭")
            click("移除附件")
    page.reload(wait_until="networkidle")
    if args.live:
        click("问诊记录")
        page.get_by_role("button", name="请描述图中内容", exact=False).first.click()
        expect(page.locator(".learning")).to_have_count(2)
        expect(page.locator(".mine .original")).to_have_count(0)
        expect(page.get_by_text("画面未留存", exact=True)).to_have_count(2)
        click("新问诊")
    click("隐私设置")
    capture("model-picker")
    if page.locator(".model-grid button").count() > 1:
        page.locator(".model-grid button").nth(1).click()
        model = page.locator(".model-grid button[aria-pressed=true] span").inner_text()
        click("使用此模型")
        expect(page.locator(".model")).to_contain_text(model)
        click("隐私设置")
    click("同意，仅本地引导")
    send("怎么在家测血压")
    expect(page.locator(".learning img")).to_be_visible()
    click("看视频")
    check_video()
    click("看图解")
    send("有视频吗")
    expect(page.locator(".reply")).to_have_count(2)
    check_video()
    page.set_viewport_size({"width": 390, "height": 844})
    page.locator(".learning").last.scroll_into_view_if_needed()
    capture("learn-mobile")
    assert page.evaluate(
        "['.tools','.scroll','.learning'].every(s=>document.querySelector(s).scrollWidth<=document.querySelector(s).clientWidth+1)"
    )
    assert not errors, errors
    print("Attachment preview, consent, picture, playback, follow-up and mobile passed", sends)
    browser.close()
