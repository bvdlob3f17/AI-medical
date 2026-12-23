"""Use the isolated test pair. --live is an explicit opt-in to one synthetic GLM exchange."""

import argparse
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--live", action="store_true")
args = parser.parse_args()
with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1366, "height": 840})
    errors = []
    transfers = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request",
        lambda req: (
            transfers.append(req.url)
            if req.url.endswith(("/triage", "/guide", "/guide/answer"))
            else None
        ),
    )
    page.goto("http://127.0.0.1:18017/", wait_until="networkidle")
    draft = page.get_by_label("输入健康问题")

    def click(label):
        page.get_by_role("button", name=label, exact=True).click()

    draft.fill("hello")
    click("发送")
    click("同意，仅本地发送")
    expect(page.locator(".reply")).to_have_count(1)
    requests = []
    page.route("**/turns", lambda route: requests.append(route))
    draft.fill("想看懂体检报告")
    click("发送")
    expect(page.locator(".mine")).to_have_count(2, timeout=1000)
    expect(draft).to_have_value("")
    expect(page.locator(".incoming")).to_be_visible()
    click("停止生成")
    expect(draft).to_have_value("想看懂体检报告")
    expect(page.locator(".mine")).to_have_count(1)
    requests[0].abort()
    click("发送")
    page.wait_for_timeout(200)
    assert requests[0].request.post_data_json == requests[1].request.post_data_json
    requests[1].fulfill(
        status=200, content_type="text/event-stream", body='event: delta\ndata: "未完成的内容。"\n\n'
    )
    expect(draft).to_have_value("想看懂体检报告")
    expect(page.get_by_role("alert")).to_contain_text("回复中断")
    expect(page.locator(".incoming")).to_have_count(0)
    page.unroute("**/turns")
    if args.live:
        click("隐私设置")
        page.locator(".model-grid button").first.click()
        click("使用此模型")
    page.evaluate("""() => {
        let start=performance.now()
        document.addEventListener("click",()=>{start=performance.now()}, {once:true,capture:true})
        window.traces=[]
        window.replyTiming={firstSentence:null,done:null}
        const known=new Set()
        new MutationObserver(()=>{
            const incoming=document.querySelector('.incoming')
            const state=incoming?incoming.innerText:(document.querySelectorAll('.reply').length===2?'done':'')
            if (incoming?.querySelector('.live-bubble')?.innerText.includes('。') && window.replyTiming.firstSentence===null)
                window.replyTiming.firstSentence=Math.round(performance.now()-start)
            if (state==='done' && window.replyTiming.done===null)
                window.replyTiming.done=Math.round(performance.now()-start)
            if(state && !known.has(state)) {
                window.traces.push([Math.round(performance.now()-start),state.length,state==='done'])
                known.add(state)
            }
        }).observe(document.querySelector('.scroll'),{childList:true,subtree:true,characterData:true})
    }""")
    click("发送")
    if args.live:
        expect(page.locator(".incoming")).to_be_visible()
        page.screenshot(path=str(ROOT / "var/sending.png"))
        expect(page.locator(".live-bubble")).to_contain_text("。", timeout=85000)
        page.screenshot(path=str(ROOT / "var/stream.png"))
    expect(page.locator(".reply")).to_have_count(2, timeout=90000)
    if args.live:
        expect(page.locator(".reply>div>small").last).to_have_text("小知")
        timing = page.evaluate("window.replyTiming")
        print("Browser reply (ms)", timing)
        assert 0 < timing["firstSentence"] <= timing["done"]
        click("隐私设置")
        click("同意，仅本地引导")
    print("UI updates [ms, displayed length, complete]", page.evaluate("window.traces"), flush=True)
    expect(page.locator(".mine")).to_have_count(2)
    expect(page.locator(".route-card")).to_have_count(0)
    click("新问诊")
    draft.fill("我咳嗽三天了，想知道该挂哪个科？")
    click("发送")
    expect(page.locator(".route-card")).to_be_visible()
    page.screenshot(path=str(ROOT / "var/routing.png"))
    expect(page.get_by_label("选科描述")).to_have_value("我咳嗽三天了，想知道该挂哪个科？")
    click("暂不需要")
    expect(page.locator(".route-card")).to_have_count(0)
    draft.fill("最近更明显了")
    click("发送")
    expect(page.locator(".reply")).to_have_count(2)
    expect(page.locator(".route-card")).to_have_count(0)
    page.set_viewport_size({"width": 390, "height": 844})
    draft.fill("我希望转到智慧导诊")
    click("发送")
    expect(page.locator(".route-card")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.screenshot(path=str(ROOT / "var/routing-mobile.png"))
    draft.fill("突然胸痛，该挂哪个科")
    click("发送")
    expect(page.locator(".urgent")).to_contain_text("120")
    expect(page.locator(".route-card")).to_have_count(0)
    assert not errors and not transfers, (errors, transfers)
    print("Immediate echo, abort, same-key retry, interrupted stream, offer and consent boundary passed")
    b.close()
