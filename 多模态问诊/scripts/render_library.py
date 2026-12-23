"""Build original patient-education graphics and captioned WebM step guides offline."""

import json
import subprocess
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1] / "knowledge"
DRAW = r"""({topic:t,frame:f})=>{
 const ctx=document.querySelector('canvas').getContext('2d')
 const w=960,h=540,still=f<0,k=Math.floor(f/36),progress=f%36/36
 const accent={pressure:'#1164bc',sleep:'#6054bb',report:'#087c73',cough:'#15758a'}[t.id]||'#087c73'
 const pale=accent+'10'
 function box(x,y,a,b,c,r=15){ctx.fillStyle=c;ctx.beginPath();ctx.roundRect(x,y,a,b,r);ctx.fill()}
 function text(v,x,y,s,c='#16344a',weight=500,align='left',limit=875) {
  ctx.font=weight+' '+s+'px "Microsoft YaHei", sans-serif'
  ctx.fillStyle=c;ctx.textAlign=align;ctx.fillText(v,x,y,limit)
 }
 function line(x,y,u,v,c,n=3){
  ctx.strokeStyle=c;ctx.lineWidth=n;ctx.lineCap='round';ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(u,v);ctx.stroke()
 }
 box(0,0,w,h,'#f2f9fa',0);box(0,0,w,11,accent,0)
 text('知问健康     /     就医准备',44,58,23,accent,600)
 text(still?'图解  ·  3 步':'步骤   '+(k+1)+' / 3',910,58,22,accent,600,'right')
 text(t.title,44,120,43,'#132f43',700)
 if(still){
  t.steps.forEach(([a,b],i)=>{
    const y=154+108*i
    box(42,y,876,96,'#fff',19);box(64,y+21,54,54,pale,15)
    text('0'+(i+1),91,y+58,26,accent,700,'center')
    text(a,144,y+58,28,accent,700,'left',235)
    text(b,414,y+57,26,'#16344a',500,'left',477)
  })
 }else{
  box(42,152,876,306,'white',27)
  const part=Math.min(1,progress*6)
  ctx.save();ctx.translate(0,(1-part)*16);ctx.globalAlpha=0.3+part*.7
  text(t.steps[k][0],480,245,45,accent,700,'center',795)
  text(t.steps[k][1],480,314,34,'#16344a',500,'center',806)
  ctx.restore()
  t.steps.forEach((s,i)=>{
   const x=198+i*282
   if(i<2) {line(x+30,392,x+252,392,'#dfeff0',7)
    line(x+30,392,x+30+(i<k?222:i===k?222*progress:0),392,accent,7)}
   const r=(i===k?28+3*Math.sin(progress*2*Math.PI):24)
   box(x-r,392-r,r*2,r*2,i<=k?accent:'#e9f0f2',r)
   text(''+(i+1),x,401,25,i<=k?'white':'#607e8a',700,'center')
  })
  box(0,532,960*((f+1)/108),8,accent,0)
 }
 text('资料依据  ·  '+t.source,46,505,19,'#507184')
 text('健康教育    /    不能替代诊疗',914,505,19,'#507184',500,'right')
 return document.querySelector('canvas').toDataURL().split(',')[1]
}"""


def main():
    import base64

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content('<canvas width="960" height="540"></canvas>')
        for t in json.loads((ROOT / "catalog.json").read_text(encoding="utf8"))["topics"]:
            import re

            assert re.fullmatch("[a-z0-9_-]+", t["id"]) and isinstance(t["revision"], int)
            base = ROOT / f"{t['id']}-v{t['revision']}"

            def draw(frame, topic=t):
                return base64.b64decode(page.evaluate(DRAW, {"topic": topic, "frame": frame}))

            base.with_suffix(".png").write_bytes(draw(-1))
            frames = b"".join(draw(n) for n in range(108))
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-y",
                    "-framerate",
                    "9",
                    "-i",
                    "pipe:0",
                    "-an",
                    "-c:v",
                    "libvpx-vp9",
                    "-crf",
                    "27",
                    "-b:v",
                    "0",
                    "-deadline",
                    "realtime",
                    "-cpu-used",
                    "5",
                    "-pix_fmt",
                    "yuv420p",
                    str(base.with_suffix(".webm")),
                ],
                input=frames,
                check=True,
            )
            print(base.name, flush=True)
        browser.close()


if __name__ == "__main__":
    main()
