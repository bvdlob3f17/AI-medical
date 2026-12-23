"use strict";
// Only the reviewed, generated fixture is used here. No remote calls or storage.
const scenarios = {
  cough: ["智慧导诊", "咳嗽应该挂什么科？", "我咳嗽三天了，应该挂什么科？",
    '<path d="m21 3-7 18-3-8-8-3 18-7Z M11 13 21 3"/>'],
  report: ["报告解读", "化验单怎么看？", "拿到检验报告，怎么看懂上面的数值和箭头？",
    '<path d="M14 3H5a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h6M14 3v6h6l-6-6M8 9h2M8 13h2M19 19l3 3"/><circle cx="16" cy="16" r="4"/>'],
  pressure: ["家庭血压", "在家如何测血压？", "想在家测量血压，能给我看一段操作视频吗？",
    '<path d="M3 12H8L10 8l3 8 2-4h6M4 9C4 2 10 2 12 6 15 2 21 3 21 9M5 15l7 6 7-6"/>'],
  sleep: ["睡眠日记", "如何记录睡眠？", "我想写一份睡眠日记，每天要记录什么？",
    '<path d="M10 3a9 9 0 1 0 11 11A9 9 0 0 1 10 3ZM18 2v6m-3-3h6"/>']
};
const screens = {
  "maas-gallery": ["模型广场", "接入兼容接口，选择模型，配置可用场景。"],
  "maas-inference": ["实时推理", "管理推理服务、调用地址、速率限制和密钥。"],
  "maas-training": ["零代码精调", "选择训练方式、数据集和参数，预估训练费用。"],
  "ops-eval": ["模型评测", "查看评测记录和通过率，在发布前核对模型表现。"],
  "ops-security": ["安全中心", "检查智能体风险、拦截事件和安全策略。"]
};
const options = {yes: "有", no: "没有", unknown: "不确定"};
const app = document.querySelector("#app");
const modal = document.querySelector("dialog");
const icon = paths => '<svg aria-hidden="true" viewBox="0 0 24 24">' + paths + '</svg>';
const arrow = icon('<path d="M4 12h16m-6-6 6 6-6 6"/>');
const reset = icon('<path d="M3 4v6h6M3 10a9 9 0 1 1 1 7"/>');
const summary = icon('<rect x="4" y="4" width="16" height="18" rx="3"/><rect x="9" y="2" width="6" height="5" rx="1"/><path d="M8 12h8m-8 5h5"/>');
const robot = '<img class="robot" alt="" src="./assets/xiaozhi.png">';
const esc = text => String(text).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
let current, node, history, mode;

function show(title, body) {
  document.querySelector("#title").textContent = title;
  document.querySelector("#sheet").innerHTML = body;
  modal.showModal();
}
document.querySelector("#close").onclick = () => modal.close();
modal.onclick = e => { if (e.target === modal) modal.close(); };

function section() {
  const hash = location.hash.slice(1);
  const isAdmin = Object.hasOwn(screens, hash);
  current = isAdmin || Object.hasOwn(scenarios, hash) ? hash : "cough";
  if (modal.open) modal.close();
  document.querySelector("#consult").toggleAttribute("aria-current", !isAdmin);
  document.querySelector("#admin").toggleAttribute("aria-current", isAdmin);
  if (isAdmin) return dashboard();
  app.innerHTML = `
    <div class="hero">${robot}
      <div><div class="kicker"><i></i> 公众体验版</div>
        <h1>你好，我是<span>小知</span><b>✦</b></h1>
        <p>选一个虚构案例，体验问诊、选科和多媒体讲解。</p>
      </div>
    </div>
    <div class="tiles" aria-label="选择虚构案例">${Object.entries(scenarios).map(([id, [title, desc, , svg]]) =>
      `<a href="#${id}" class="${id}" ${id === current ? 'aria-current="page"' : ""}>
        <span>${icon(svg)}</span><div><strong>${title}</strong><small>${desc}</small></div></a>`).join("")}
    </div>
    <article>
      <div class="line"><h2>${icon('<path d="M2 12h5l3-9 4 18 3-9h5"/>')}多模态问诊</h2>
        <div class="tools"><button data-act="summary">${summary}问诊小结</button><button data-act="reset">${reset}重新体验</button></div>
      </div>
      <div class="conversation">
        <div class="mine">${scenarios[current][2]}</div>
        <div class="assistant">${robot}<div class="reply"><div class="who">小知 <span>· 本地引导</span></div>
          <div id="answer" aria-live="polite"></div>
        </div></div>
      </div>
    </article>`;
  restart();
}
function restart() {
  node = demoData.guide;
  history = [];
  mode = current === "cough" ? "guide" : current === "pressure" ? "video" : "image";
  render();
}
function selected() {
  return history.map(([q,a]) => `<li>${esc(q)} <strong>${options[a]}</strong></li>`).join("");
}
function learning(topic) {
  const path = "./assets/" + current + "-v" + topic.revision;
  const image = `<img src="${path}.png" alt="${esc(topic.title)}">`;
  const steps = topic.steps.map(s => esc(s[1])).join("。") + "。";
  return `<p>${steps}</p>
    <div class="media">
      ${mode === "video" ? `<video controls playsinline preload="metadata" poster="${path}.png" aria-label="${esc(topic.title)}" src="${path}.webm"></video>` :
        `<button data-act="enlarge" aria-label="放大图解">${image}</button>`}
      <div><h3>${esc(topic.title)}</h3>
        <a class="source" href="${esc(topic.url)}" target="_blank" rel="noopener noreferrer">[1] ${esc(topic.source)} ↗</a>
        <div class="actions"><button data-act="switch">${mode === "video" ? "查看图解" : "播放视频"} ${arrow}</button>
        ${current === "cough" ? '<button data-act="guide">返回选科</button>' : ""}</div>
      </div>
    </div>`;
}
function guide() {
  const q = node.question;
  return `<div class="guide">
      <div class="status">${icon(scenarios.cough[3])}智慧导诊 <span>${q ? "选答 " + (history.length + 1) + " / 2" : "已完成"}</span></div>
      ${history.length ? `<ul>${selected()}</ul>` : ""}
      ${q ? `<p>${esc(q)}</p>
      <div class="choices">${Object.entries(options).map(([k,label]) => `<button data-pick="${k}">${label}</button>`).join("")}</div>`
      : `<h3>${esc(node.department)}</h3><p>根据案例中的${esc(node.signals.join("、"))}初步匹配，请以医院分诊为准。</p>`}
    </div>
    <div class="actions">
      ${q ? '<button data-act="result">直接看选科结果 ' + arrow + '</button>' : ""}
      <button data-act="switch">就诊前怎么记录？</button>
      ${history.length || !q ? '<button data-act="undo">返回上一步</button>' : ""}
    </div>`;
}
function render() {
  const topic = demoData.topics[current];
  document.querySelector("#answer").innerHTML = mode === "guide" ? guide() : learning(topic);
}
function dashboard() {
  const [title, note] = screens[current];
  app.innerHTML = `<section class="dashboard">
    <div class="kicker"><i></i>只读截图</div><h1>MaaS 管理台</h1>
    <div class="tabs">${Object.entries(screens).map(([id,[label]]) =>
      `<a href="#${id}" ${id === current ? 'aria-current="page"' : ""}>${label}</a>`).join("")}</div>
    <article><div class="line"><p>${note}</p><a class="link" href="./assets/${current}.png" target="_blank" rel="noopener noreferrer">查看原图 ↗</a></div>
    <img src="./assets/${current}.png" alt="${title}界面截图"></article>
    </section>`;
}
app.onclick = e => {
  const btn = e.target.closest("button");
  if (!btn) return;
  const act = btn.dataset.act;
  const topic = demoData.topics[current];
  if (act === "reset") return restart();
  if (act === "summary") {
    return show("虚构案例 · 问诊小结", `<p>${scenarios[current][2]}</p>
      ${current === "cough" ? `<ul>${selected()}</ul><p>${node.question ? "选科追问尚未完成" : "案例匹配科室 · " + esc(node.department)}</p>` : ""}
      <h3>${esc(topic.title)}</h3><ol>${topic.steps.map(step => `<li>${esc(step[1])}</li>`).join("")}</ol>
      <a class="source" href="${esc(topic.url)}" target="_blank" rel="noopener noreferrer">[1] ${esc(topic.source)} ↗</a>`);
  }
  if (act === "enlarge") return show(topic.title, btn.innerHTML);
  if (act === "switch") mode = mode === "image" ? "video" : "image";
  if (act === "guide") mode = "guide";
  if (act === "result") node = {...node, question: null};
  if (act === "undo") {
    const original = history.reduce((n,[,a]) => n.next[a], demoData.guide);
    if (!original.question || node.question) history.pop();
    node = history.reduce((n,[,a]) => n.next[a], demoData.guide);
  }
  if (btn.dataset.pick) {
    history.push([node.question,btn.dataset.pick]);
    node = node.next[btn.dataset.pick];
  }
  render();
  if (act === "switch" && mode === "video") document.querySelector("video").play().catch(() => {});
  const box = document.querySelector("#answer");
  box.querySelector("button")?.focus({preventScroll:true});
  box.scrollIntoView({block:"nearest"});
};
window.addEventListener("hashchange", section);
section();
