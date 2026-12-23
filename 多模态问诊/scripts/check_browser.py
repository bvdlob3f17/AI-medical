"""Exercise an isolated running pair. --live opts into the configured GLM and triage."""

import argparse
import io
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--url", default="http://127.0.0.1:18017")
parser.add_argument("--live", action="store_true")
args = parser.parse_args()
if args.live and args.url != "http://127.0.0.1:18017":
    parser.error("--live requires the isolated -TestPair instance")


def image_bytes():
    img = Image.new("RGB", (720, 180), "white")
    font_path = Path("C:/Windows/Fonts/msyh.ttc")
    if font_path.exists():
        font = ImageFont.truetype(str(font_path), 38)
        ImageDraw.Draw(img).text(
            (25, 25), "体检报告   测试样本\n血红蛋白 136 g/L", font=font, fill="black"
        )
    else:
        ImageDraw.Draw(img).text((25, 25), "TEST 136 g/L", font_size=45, fill="black")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


with sync_playwright() as p:
    browser = p.chromium.launch(
        args=[
            "--use-fake-device-for-media-stream",
            "--use-fake-ui-for-media-stream",
            "--use-file-for-fake-audio-capture=" + str(ROOT / "models/zh/0.wav"),
        ]
    )
    page = browser.new_page(viewport={"width": 1366, "height": 820})
    page.set_default_timeout(15000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(args.url, wait_until="networkidle")

    def click(name):
        page.get_by_role("button", name=name, exact=True).click()

    def say(text):
        page.get_by_label("输入健康问题").fill(text)
        click("发送")

    say("咳嗽三天，没有发烧")
    click("同意并发送" if args.live else "同意，仅本地发送")
    expect(page.locator(".reply")).to_have_count(1, timeout=65000)
    say("干咳，晚上更明显")
    expect(page.locator(".reply")).to_have_count(2, timeout=65000)
    print("Turns:", page.locator(".reply small").all_text_contents(), flush=True)
    page.screenshot(path=str(ROOT / "var/conversation.png"))
    click("问诊小结")
    expect(page.get_by_role("dialog")).to_contain_text("没有发烧")
    click("关闭")
    if args.live:
        assert all(t == "小知" for t in page.locator(".reply>div>small").all_text_contents())
        expect(page.locator(".route-card")).to_contain_text("症状变化")
        expect(page.get_by_label("选科描述")).to_have_value("咳嗽三天，没有发烧；干咳，晚上更明显")
        click("同意并查看科室")
        expect(page.locator(".guide-dept")).to_contain_text("呼吸内科")
        click("保存并打开完整导诊")
        expect(page.get_by_test_id("received")).to_be_visible()
        expect(page.get_by_test_id("chat-list")).to_contain_text("咳嗽三天，没有发烧；干咳，晚上更明显")
        assert "#consult" not in page.url
        page.screenshot(path=str(ROOT / "var/triage.png"))
        page.get_by_role("link", name="返回原问诊").click()
        expect(page.locator(".reply")).to_have_count(2)
        print("Triage handoff and session restoration passed", flush=True)
        browser.close()
        assert not errors, errors
        raise SystemExit()
    click("新问诊")
    click("语音输入")
    click("开始录音")
    stop = page.get_by_role("button", name=re.compile("结束录音"))
    expect(stop).to_be_visible()
    page.wait_for_timeout(5600)
    stop.click()
    expect(page.get_by_role("dialog").locator("textarea")).to_have_value(re.compile(r"[\u4e00-\u9fff]+"))
    click("关闭")
    expect(page.get_by_label("输入健康问题")).to_have_value("")
    print("Simulated microphone and unconfirmed transcript discard passed", flush=True)
    click("上传报告")
    sample = image_bytes()
    (ROOT / "var/report-sample.png").write_bytes(sample)
    page.locator("input[type=file]").set_input_files(
        {"name": "test.png", "mimeType": "image/png", "buffer": sample}
    )
    click("确认加入")
    expect(page.get_by_label("输入健康问题")).to_have_value(re.compile(".*136.*", re.DOTALL))
    click("语音输入")
    page.locator("input[type=file]").set_input_files(ROOT / "models/zh/0.wav")
    click("确认加入")
    click("发送")
    expect(page.locator(".reply")).to_have_count(1)
    expect(page.locator(".mine")).to_contain_text("介绍")
    expect(page.locator(".mine")).to_contain_text("136")
    page.set_viewport_size({"width": 390, "height": 844})
    click("问诊记录")
    page.get_by_role("button", name="删除记录").first.click()
    click("确认删除")
    page.get_by_role("button", name="咳嗽三天，没有发烧").click()
    expect(page.locator(".reply")).to_have_count(2)
    say("突然胸痛，喘不过气")
    expect(page.locator(".urgent")).to_contain_text("120")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert not errors, errors
    print("OCR + ASR, history, deletion, resumed chat and emergency stop passed")
    browser.close()
