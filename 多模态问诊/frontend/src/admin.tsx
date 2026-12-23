import { useState, useEffect, useRef, type ReactNode, type FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import {
  LayoutDashboard,
  LibraryBig,
  Database,
  Boxes,
  Cpu,
  ChartNoAxesCombined,
  ShieldCheck,
  Users,
  Activity,
  ArrowUpRight,
  LogOut,
  RefreshCw,
  Search,
  Plus,
  X,
  ArrowRight,
  Menu,
  Sparkles,
  BookOpen,
  ChevronRight,
  Radio,
  FlaskConical,
  LockKeyhole,
  PanelLeft,
  ScanLine,
} from 'lucide-react'
import './admin.css'
import { Platform, serviceNav, trainNav, Plaza, LinePlot, ReviewPanel } from './Platform'
import './platform.css'

type Row = Record<string, any>
type Tab =
  (typeof nav)[number][0] | (typeof serviceNav)[number][0] | (typeof trainNav)[number][0] | '模型广场'
const nav = [
  ['工作台', LayoutDashboard, '概览'],
  ['知识库', LibraryBig, '知识与数据'],
  ['数据集', Database, ''],
  ['模型与推理', Boxes, '模型工坊'],
  ['模型训练', Cpu, ''],
  ['模型评测', ChartNoAxesCombined, ''],
  ['安全中心', ShieldCheck, '治理'],
  ['成员与审计', Users, ''],
] as const
const tabs = [...nav, ...serviceNav, ...trainNav, Plaza]
const fromHash = (): Tab =>
  tabs.find(([name]) => '#' + encodeURIComponent(name) === location.hash)?.[0] || '工作台'
const roles: Row = {
  admin: '管理员',
  editor: '知识编辑',
  reviewer: '知识审核',
  operator: '模型工程师',
  auditor: '安全审计员',
}
const states: Row = {
  queued: '排队中',
  running: '执行中',
  done: '已完成',
  failed: '失败',
  cancelled: '已取消',
  closed: '已关闭',
  review: '研判中',
  open: '待处理',
}
const rules: Row = {
  pii: '个人信息保护',
  prompt: '指令注入防护',
  visual: '图像与视频分析',
  cloud: '问诊外部模型',
  search: '联网知识检索',
  triage: '导诊大模型',
  maps: '地图与定位工具',
  login: '登录失败',
  output: '模型输出风险',
}
const descriptions: Row = {
  pii: '问诊自动遮盖，导诊拦截',
  prompt: '拦截可疑指令并记录事件',
  visual: '仅允许经患者授权的画面',
  cloud: '关闭后仍可使用本机模型',
  search: '仅使用审核过的检索词',
  triage: '关闭后使用本地分诊规则',
  maps: '关闭后只使用离线信息',
}
const trainSample =
  '想看懂检验报告\treport\n化验单说明和参考区间\treport\n检验报告怎么看\treport\n报告解读要注意什么\treport\n血压测量方法\tpressure\n在家如何量血压\tpressure\n量血压的步骤\tpressure\n如何测血压\tpressure\n想知道怎么记录咳嗽\tcough\n咳嗽怎么记录\tcough\n咳嗽日记\tcough\n睡眠记录怎么做\tsleep\n如何记录睡眠\tsleep\n睡眠日记\tsleep'
const evalSample =
  '检验报告如何解读\treport\n化验单的参考区间\treport\n测量血压的步骤\tpressure\n如何记录咳嗽\tcough\n我想做睡眠日记\tsleep\n在家如何测血压\tpressure'
const sftSample =
  '如何看体检报告\t请先核对检查项目、采样日期、数值和单位，再结合本次报告的参考区间向医生咨询。\n怎么准备检验单\t请带上原始检验单，记录检查项目和日期，保留单位和参考区间。'
const empty = () => ({
  id: '',
  title: '',
  source: '',
  url: '',
  terms: [],
  actions: ['如何', '怎么'],
  query: '',
  relevant: [],
  steps: [
    ['', ''],
    ['', ''],
    ['', ''],
  ],
  reviewBy: new Date(Date.now() + 31536000000).toISOString().slice(0, 10),
  revision: 1,
  enabled: true,
  image: '',
  video: '',
})
const time = (n: number) =>
  new Date(n * 1000).toLocaleString('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  })
const percentage = (n: number) => Math.round(n * 1000) / 10 + '%'
const active = (x: Row) => x?.enabled && x.reviewBy >= new Date().toLocaleDateString('sv-SE')
const modelOK = (m: Row, p: Row) => !p.disabled.includes(m.id) && (p.cloud || m.local)
const pending = (j: Row) => ['running', 'queued'].includes(j.status)
function file(t: Row, k: string) {
  return t[k] ?? t.id + '-v' + t.revision + (k === 'image' ? '.png' : '.webm')
}
function exportData(name: string, rows: unknown) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(rows, null, 2)], { type: 'application/json' }),
  )
  const a = document.createElement('a')
  a.href = url
  a.download = name + '.json'
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 2000)
}
async function api(path: string, body?: unknown, method = body ? 'POST' : 'GET'): Promise<Row> {
  const binary = body instanceof File
  const res = await fetch('/api/maas/' + path, {
    method,
    headers: { 'X-Zhiwen': '1', ...(binary ? {} : { 'Content-Type': 'application/json' }) },
    body: binary ? body : body ? JSON.stringify(body) : undefined,
  })
  const data = await res.json()
  if (!res.ok) {
    if (res.status === 401 && path !== 'login') window.dispatchEvent(new Event('expired'))
    throw Error(data.detail || '服务暂不可用')
  }
  return data
}
function Tag({ children, tone = '' }: { children: ReactNode; tone?: string }) {
  return <span className={'tag ' + tone}>{children}</span>
}
function Table({
  titles,
  rows,
  empty = '暂无记录',
}: {
  titles: string[]
  rows: ReactNode[][]
  empty?: string
}) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            {titles.map((t) => (
              <th key={t}>{t}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {row.map((cell, j) => (
                <td key={j} data-label={titles[j]}>
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && (
        <div className="empty">
          <ScanLine />
          {empty}
        </div>
      )}
    </div>
  )
}
function Section({
  title,
  actions,
  children,
}: {
  title: string
  actions?: ReactNode
  children: ReactNode
}) {
  return (
    <section>
      <div className="bar">
        <h3>{title}</h3>
        <div className="flex">{actions}</div>
      </div>
      {children}
    </section>
  )
}
function Toggle({
  value,
  onChange,
  disabled = false,
  label,
}: {
  value: boolean
  onChange: () => void
  disabled?: boolean
  label: string
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-label={label}
      aria-checked={value}
      className={'toggle ' + (value ? 'yes' : '')}
      disabled={disabled}
      onClick={onChange}
    >
      <i />
    </button>
  )
}
function Trend({ values }: { values: number[] }) {
  const max = Math.max(1, ...values)
  const pts = values.map((v, i) => [20 + 90 * i, 132 - (v * 104) / max])
  const coords = pts.map((p) => p.join(',')).join(' ')
  return (
    <div className="trend">
      <svg viewBox="0 0 580 172" role="img" aria-label={'最近七天问诊轮数 ' + values.join('、')}>
        <defs>
          <linearGradient id="shade" x1="0" y1="0" x2="0" y2="1">
            <stop stopColor="#16ad99" stopOpacity=".23" />
            <stop offset="1" stopColor="#16ad99" stopOpacity="0" />
          </linearGradient>
        </defs>
        {[28, 63, 98, 132].map((y) => (
          <path key={y} stroke="#dce6ea" strokeDasharray="4 5" d={'M20 ' + y + 'H560'} />
        ))}
        <polygon points={'20,132 ' + coords + ' 560,132'} fill="url(#shade)" />
        <polyline points={coords} fill="none" stroke="#0f9d88" strokeWidth="3" strokeLinejoin="round" />
        {pts.map(([x, y], i) => (
          <g key={i}>
            <circle cx={x} cy={y} r="4" fill="white" stroke="#0f9d88" strokeWidth="2.5" />
            <text x={x} y={y - 12}>
              {values[i]}
            </text>
            <text x={x} y="159">
              {i === 6 ? '近24h' : 6 - i + '天前'}
            </text>
          </g>
        ))}
      </svg>
    </div>
  )
}
function App() {
  const [data, set] = useState<Row | null>(null),
    [tri, setTri] = useState<Row>({}),
    [tab, go] = useState<Tab>(fromHash),
    [narrow, fold] = useState(false),
    [picked, pick] = useState(''),
    [modal, open] = useState(''),
    [row, select] = useState<Row>({}),
    [f, fill] = useState<Row>({}),
    [tip, note] = useState(''),
    [busy, wait] = useState(false),
    [query, filter] = useState(''),
    [menu, show] = useState(false),
    [loaded, ready] = useState(false)
  const dialog = useRef<HTMLDialogElement>(null)
  const error = (e: any) => note(e.message || '服务连接失败')
  const reload = async () => {
    const [s, c] = await Promise.all([api('state'), api('console')])
    s.console = c
    set(s)
    return s
  }
  const triage = () =>
    api('triage')
      .then(setTri)
      .catch(() => setTri({ error: true }))
  useEffect(() => {
    const reset = () => {
      set(null)
      setTri({})
      open('')
      select({})
      fill({})
      go('工作台')
    }
    const hash = () => {
      go(fromHash())
      open('')
      show(false)
      filter('')
    }
    window.addEventListener('hashchange', hash)
    window.addEventListener('expired', reset)
    reload()
      .then(triage)
      .catch(() => {})
      .finally(() => ready(true))
    return () => {
      window.removeEventListener('expired', reset)
      window.removeEventListener('hashchange', hash)
    }
  }, [])
  const working =
    !!data?.jobs.some(pending) ||
    !!data?.console.batches.some((r: Row) => ['validating', 'in_progress'].includes(r.status))
  useEffect(() => {
    if (working) {
      const id = setInterval(() => reload().catch(error), 2200)
      return () => clearInterval(id)
    }
  }, [working])
  useEffect(() => {
    if (modal) dialog.current?.showModal()
    else dialog.current?.close()
  }, [modal])
  useEffect(() => {
    if (tip) {
      const id = setTimeout(() => note(''), 5500)
      return () => clearTimeout(id)
    }
  }, [tip])
  async function run(fn: () => Promise<any>, msg = '') {
    if (busy) return
    wait(true)
    note('')
    try {
      await fn()
      if (msg) note(msg)
    } catch (e) {
      error(e)
    } finally {
      wait(false)
    }
  }
  const patch = (fields: Row) => fill((prev) => ({ ...prev, ...fields }))
  function popup(title: string, info: Row = {}, value: Row = {}) {
    select(info)
    fill(value)
    note('')
    open(title)
  }
  function navigate(next: Tab) {
    location.hash = encodeURIComponent(next)
    go(next)
    show(false)
    filter('')
    open('')
    window.scrollTo(0, 0)
  }
  async function save(path: string, body?: Row, verb?: string) {
    const res = await api(path, body, verb)
    await reload()
    open('')
    return res
  }
  const act = (path: string, body?: Row, verb?: string, msg = '操作已完成') =>
    run(() => save(path, body, verb), msg)
  const logo = (
    <div className="brand">
      <img src="/mark.svg" />
      知问 <b>MaaS</b>
    </div>
  )
  if (!loaded) return <div className="empty">正在连接管理服务…</div>
  if (!data)
    return (
      <main className="login">
        <div className="intro">
          {logo}
          <div className="orbit">
            <div />
            <div />
            <div />
            <Activity size={68} />
          </div>
          <h1>医疗智能体管理平台</h1>
          <p>统一管理问诊与导诊的知识、模型和安全策略</p>
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault()
            run(async () => {
              await api('login', { token: f.token })
              fill({})
              await reload()
              go(fromHash())
              triage()
            })
          }}
        >
          <div className="badge">
            <LockKeyhole size={24} />
          </div>
          <h2>登录管理台</h2>
          <p>仅限授权成员访问</p>
          <label>
            管理凭证
            <input
              type="password"
              required
              autoComplete="current-password"
              placeholder="输入管理凭证"
              value={f.token || ''}
              onChange={(e) => patch({ token: e.target.value })}
            />
          </label>
          <button className="primary" disabled={busy}>
            {busy ? '正在验证…' : '登录'}
            <ArrowRight />
          </button>
          {tip && (
            <p className="red" role="alert">
              {tip}
            </p>
          )}
          <small>
            首次登录请从本机项目目录读取
            <br />
            <code>var/maas/admin.key</code>
          </small>
          <a href="/">
            返回患者问诊端 <ArrowUpRight />
          </a>
        </form>
      </main>
    )
  const { user, stats, policy: p } = data,
    admin = user.role === 'admin',
    ops = admin || user.role === 'operator',
    editor = admin || user.role === 'editor',
    reviewer = admin || user.role === 'reviewer',
    audit = admin || user.role === 'auditor'
  const docs: Row[] = data.documents,
    models: Row[] = [
      ...data.models,
      ...data.console.providers.filter(
        (m: Row) => m.enabled && !['embedding', 'rerank'].includes(m.protocol),
      ),
    ],
    sets: Row[] = data.datasets,
    jobs: Row[] = data.jobs,
    live = docs.filter((d) => active(d.live)),
    trained = jobs.filter((j) => j.status === 'done' && j.task === 'train')
  const names: Row = {
    router: '知识路由 · Softmax',
    lora: 'Qwen2.5 · LoRA',
    rules: '本地知识检索',
    ...Object.fromEntries([...models, ...trained].map((m) => [m.id, m.name])),
  }
  const choices = [{ id: 'rules' }, ...models.filter((m) => modelOK(m, p)), ...trained]
  const label = (id: string) => names[id] || id?.slice(0, 12) || '未部署'
  const count = stats.activity.reduce((a: number, b: number) => a + b, 0)
  const safePolicy = (change: Row) => {
    const { rev, disabled, pii, prompt, search, cloud, visual, maps, triage: tg } = p
    run(async () => {
      await save(
        'policy',
        { rev, disabled, pii, prompt, search, cloud, visual, maps, triage: tg, ...change },
        'PUT',
      )
      triage()
    }, '策略已更新')
  }
  const toggler = (m: Row) => (
    <Toggle
      label={'启用 ' + m.name}
      disabled={!admin || busy}
      value={!p.disabled.includes(m.id)}
      onChange={() =>
        safePolicy({
          disabled: p.disabled.includes(m.id)
            ? p.disabled.filter((s: string) => s !== m.id)
            : [...p.disabled, m.id],
        })
      }
    />
  )
  const add = (text: string, click: () => void) => (
    <button className="primary" onClick={click}>
      <Plus />
      {text}
    </button>
  )
  const start = (task: string, model = '', dataset = '') =>
    popup(
      task === 'train' ? '创建训练任务' : task === 'eval' ? '发起评测' : '批量推理',
      {},
      {
        task,
        model: model || (task === 'train' ? 'router' : 'rules'),
        epochs: model === 'lora' ? 1 : 100,
        lr: model === 'lora' ? 0.0002 : 2,
        rank: 8,
        dataset: dataset || sets.find((s) => !s.archived)?.id || '',
        external: false,
      },
    )
  const edit = (d?: Row) =>
    popup(d ? '编辑知识' : '新增知识', d || { rev: 0 }, structuredClone(d?.draft || d?.live || empty()))
  const inspectJob = (j: Row) => run(async () => popup('任务详情', await api('jobs/' + j.id)))
  const taskTable = (list: Row[]) => (
    <Table
      titles={['任务名称', '模型 / 方案', '状态', '结果', '操作']}
      rows={list.map((j) => [
        <>
          <b>{j.name}</b>
          <small>{time(j.created)}</small>
        </>,
        label(j.model),
        <Tag tone={j.status === 'failed' ? 'bad' : pending(j) ? 'warm' : ''}>{states[j.status]}</Tag>,
        pending(j)
          ? j.progress + '%'
          : j.status !== 'done'
            ? '—'
            : j.task === 'train'
              ? j.parameters.toLocaleString() + ' 参数'
              : j.task === 'eval'
                ? percentage(j.accuracy) + ' 命中'
                : j.count + ' 条',
        <div className="flex">
          <button onClick={() => inspectJob(j)}>详情</button>
          {pending(j) && ops && (
            <button onClick={() => act('jobs/' + j.id, undefined, 'DELETE')}>取消</button>
          )}
          {j.status === 'done' && j.task === 'train' && ops && (
            <button onClick={() => start('eval', j.id)}>测评</button>
          )}
          {j.task === 'eval' && j.status === 'done' && admin && j.model !== 'rules' && (
            <button onClick={() => popup('发布服务', j)}>部署</button>
          )}
        </div>,
      ])}
      empty="还没有任务"
    />
  )
  const status = (d: Row) =>
    d.draft ? (
      <Tag tone="warm">待审核</Tag>
    ) : active(d.live) ? (
      <Tag>已发布</Tag>
    ) : (
      <Tag tone="gray">{d.live?.enabled ? '已过期' : '已下架'}</Tag>
    )
  const triStatus = tri.counts
    ? tri.mode === 'llm_agent'
      ? tri.model
      : '本地分诊规则'
    : tri.error
      ? '暂不可用'
      : '读取中'
  const missingEndpoint = p.endpoint && !choices.some((m) => m.id === p.endpoint)
  const due = docs.filter(
    (d) =>
      d.live?.enabled && new Date(d.live.reviewBy + 'T23:59:59').getTime() < Date.now() + 30 * 86400000,
  )
  const protection = [
    ['敏感信息与指令拦截', p.prompt && p.pii, '请在下方开启两项输入防护'],
    ['知识复审', !due.length, due.length + ' 条知识已过期或将在 30 天内到期'],
    ['导诊服务连接', !!tri.counts, tri.error ? '请检查本机导诊服务' : '正在获取导诊状态'],
    ['已部署模型配置', !missingEndpoint, '所选模型不可用，请重新发现、启用或回滚'],
    ['风险处置', !stats.open, stats.open + ' 项事件尚未研判'],
  ] as const
  const titleActions: Partial<Record<Tab, ReactNode>> = {
    安全中心: (
      <button
        className="outline"
        disabled={busy}
        onClick={() =>
          run(async () => {
            await Promise.all([reload(), triage()])
          }, '已刷新策略、事件与导诊连接')
        }
      >
        <RefreshCw />
        重新检查
      </button>
    ),
    知识库: (
      <>
        <button className="outline" onClick={() => popup('检索测试', {}, { query: '如何看检验报告' })}>
          <Search />
          检索测试
        </button>
        {editor && add('新增知识', () => edit())}
      </>
    ),
    数据集:
      (editor || ops) &&
      add('创建数据集', () =>
        popup('创建数据集', {}, { name: '', text: '', augment: false, synthetic: false }),
      ),
    模型训练: ops && add('创建训练任务', () => start('train')),
    模型评测: ops && add('发起评测', () => start('eval')),
    成员与审计: admin && add('创建凭证', () => popup('创建凭证', {}, { days: 30, role: 'editor' })),
    模型与推理: ops && (
      <>
        <button
          className="outline"
          onClick={() =>
            run(async () => {
              const res = await api('discover', {})
              await reload()
              note('发现 ' + res.detected + ' 个本机对话模型')
            })
          }
        >
          <Radio />
          发现本机模型
        </button>
        <button
          className="primary"
          onClick={() => popup('推理体验', {}, { model: p.endpoint ? '' : choices[0].id })}
        >
          <Sparkles />
          推理体验
        </button>
      </>
    ),
  }
  const group = serviceNav.some(([n]) => n === tab)
    ? '模型服务'
    : trainNav.some(([n]) => n === tab)
      ? '模型训练与托管'
      : tab === '模型广场'
        ? tab
        : '工作台'
  const rail =
    group === '模型服务'
      ? serviceNav
      : group === '模型训练与托管'
        ? trainNav
        : group === '模型广场'
          ? [Plaza]
          : nav
  return (
    <div
      className={
        'shell v1 ' +
        (narrow ? 'fold ' : '') +
        (group === '工作台' ? 'home ' : '') +
        (menu ? 'mobile' : '')
      }
    >
      <aside>
        <button className="foldRail" title="折叠或展开侧栏" onClick={() => fold(!narrow)}>
          <Menu />
        </button>
        <div className="nav">
          {rail.map(([name, Icon, group]) => (
            <div key={name}>
              {group && <small>{group}</small>}
              <button
                title={name}
                aria-label={name}
                className={tab === name ? 'selected' : ''}
                onClick={() => navigate(name)}
              >
                <Icon />
                <span>{name}</span>
                {name === '安全中心' && !!stats.open && <em>{stats.open}</em>}
              </button>
            </div>
          ))}
        </div>
        <footer>
          <a href="/" target="_blank" rel="noreferrer">
            <PanelLeft />
            <span>患者问诊端</span>
            <ArrowUpRight />
          </a>
          <small>v1.0</small>
        </footer>
      </aside>
      <div className="workspace">
        <header>
          <button className="hamb" aria-label="打开菜单" onClick={() => show(!menu)}>
            <Menu />
          </button>
          {logo}
          <div className="topNav">
            {(
              [
                ['工作台', '工作台'],
                ['模型广场', '模型广场'],
                ['模型服务', '实时推理'],
                ['模型训练与托管', '零代码精调'],
                ['知识库', '知识库'],
                ['智能体安全', '安全中心'],
              ] as const
            ).map(([name, to]) => (
              <button
                key={name}
                className={
                  to === tab ||
                  (name === group && group !== '工作台') ||
                  (name === '工作台' && group === '工作台' && !['安全中心', '知识库'].includes(tab))
                    ? 'active'
                    : ''
                }
                onClick={() => navigate(to)}
              >
                {name}
              </button>
            ))}
          </div>
          <div className="spacer" />
          <button
            title="刷新"
            aria-label="刷新"
            onClick={() =>
              run(async () => {
                await reload()
                triage()
              }, '已刷新')
            }
          >
            <RefreshCw />
          </button>
          <div className="avatar">{user.name[0]}</div>
          {user.name}
          <button
            title="退出登录"
            aria-label="退出登录"
            onClick={() =>
              run(async () => {
                await api('logout', {})
                window.dispatchEvent(new Event('expired'))
              })
            }
          >
            <LogOut />
          </button>
        </header>
        <main>
          {(group === '工作台' || tab === '数据集' || tab === '模型评测') && (
            <div className="heading">
              <div>
                <h1>{tab === '安全中心' ? '智能体安全中心' : tab}</h1>
                {tab === '工作台' && <p>查看问诊与导诊的运行情况，管理知识和模型服务。</p>}
              </div>
              <div className="flex">{titleActions[tab]}</div>
            </div>
          )}
          {group !== '工作台' && (
            <Platform
              key={tab}
              {...{ data, tab, api, reload, note, taskTable, start, picked }}
              go={(t: string, id?: string) => {
                pick(id || '')
                navigate(t as Tab)
              }}
            />
          )}
          {tab === '工作台' && (
            <>
              <div className="metrics">
                {[
                  [Activity, '近 7 天问诊', count, '轮', '工作台'],
                  [BookOpen, '已发布知识', live.length, '条', '知识库'],
                  [
                    Boxes,
                    '可用对话模型',
                    models.filter((m) => modelOK(m, p)).length,
                    '个',
                    '模型与推理',
                  ],
                  [ShieldCheck, '待处置风险', stats.open, '项', '安全中心'],
                ].map(([Icon, title, n, unit, target]: any) => (
                  <button className="metric" key={title} onClick={() => navigate(target)}>
                    <span>{title}</span>
                    <div className="badge">
                      <Icon />
                    </div>
                    <strong>{n}</strong> {unit}
                  </button>
                ))}
              </div>
              <div className="pair">
                <Section title="问诊趋势" actions={<Tag tone="gray">最近 7 天 · 轮</Tag>}>
                  <Trend values={stats.activity} />
                </Section>
                <Section
                  title="智能体运行状态"
                  actions={
                    <button onClick={() => navigate('安全中心')}>
                      安全中心 <ChevronRight />
                    </button>
                  }
                >
                  {[
                    [Sparkles, '智能问诊', stats.chats + ' 个保留会话', '服务在线'],
                    [Radio, '智慧导诊', triStatus, tri.counts ? '已连接' : '未连接'],
                    [
                      LibraryBig,
                      '共享知识库',
                      live.length + ' 条有效知识',
                      p.search ? '可联网' : '仅本地',
                    ],
                  ].map(([Icon, name, desc, s]: any) => (
                    <div key={name} className="line">
                      <div className="badge">
                        <Icon />
                      </div>
                      <div className="spacer">
                        <b>{name}</b>
                        <small>{desc}</small>
                      </div>
                      <Tag tone={s === '未连接' ? 'warm' : ''}>{s}</Tag>
                    </div>
                  ))}
                </Section>
              </div>
              <Section title="常用操作">
                <div className="quick">
                  {(
                    [
                      ['知识库', LibraryBig, '维护图文、视频与引用来源'],
                      ['数据集', Database, '清洗并管理样本版本'],
                      ['模型训练', Cpu, '训练路由模型或微调大模型'],
                      ['模型评测', FlaskConical, '检查质量、时延与安全'],
                    ] as const
                  ).map(([name, Icon, desc]) => (
                    <button key={name} onClick={() => navigate(name)}>
                      <Icon />
                      <b>{name}</b>
                      <small>{desc}</small>
                      <ChevronRight />
                    </button>
                  ))}
                </div>
              </Section>
              <Section
                title="最近任务"
                actions={
                  <button onClick={() => navigate('模型训练')}>
                    训练管理 <ArrowRight />
                  </button>
                }
              >
                {taskTable(jobs.slice(0, 4))}
              </Section>
            </>
          )}
          {tab === '知识库' && (
            <>
              <Section
                title="多模态知识库"
                actions={
                  <div className="find">
                    <Search />
                    <input
                      placeholder="搜索标题、来源或关键词"
                      value={query}
                      onChange={(e) => filter(e.target.value)}
                    />
                  </div>
                }
              >
                <Table
                  titles={['知识条目', '内容形式', '来源', '状态', '复审日期', '操作']}
                  rows={docs
                    .filter((d) =>
                      JSON.stringify(d.draft || d.live)
                        .toLowerCase()
                        .includes(query.toLowerCase()),
                    )
                    .map((d) => {
                      const t = d.draft || d.live
                      return [
                        <>
                          <b>{t.title}</b>
                          <small>
                            {t.id} · v{t.revision}
                          </small>
                        </>,
                        ['文字', file(t, 'image') && '图片', file(t, 'video') && '视频']
                          .filter(Boolean)
                          .join(' / '),
                        t.source,
                        status(d),
                        t.reviewBy,
                        <div className="flex">
                          <button onClick={() => popup('知识详情', d, { t })}>查看</button>
                          {editor && <button onClick={() => edit(d)}>编辑</button>}
                        </div>,
                      ]
                    })}
                />
              </Section>
              <Section title="智慧导诊 · 规则知识目录" actions={<Tag tone="gray">只读</Tag>}>
                {tri.counts ? (
                  <div className="pad">
                    <b>
                      {tri.counts.departments} 个科室　 {tri.counts.diseases} 种疾病　{' '}
                      {tri.counts.symptoms} 项症状　 {tri.counts.red_flags} 条危险信号规则
                    </b>
                    <p>{tri.departments.join('　')}</p>
                  </div>
                ) : (
                  <div className="pad">导诊服务暂不可用</div>
                )}
              </Section>
            </>
          )}
          {tab === '数据集' && (
            <Section title="数据集版本" actions={<small>按名称自动递增版本 · 仅用于虚构样本</small>}>
              <Table
                titles={['数据集', '有效样本', '清洗去重', '增强', '创建时间', '操作']}
                rows={sets.map((s) => [
                  <>
                    <b>
                      {s.name} · v{s.version}
                    </b>
                    <small>{s.author}</small>
                  </>,
                  s.count,
                  s.removed,
                  s.added,
                  time(s.updated),
                  <div className="flex">
                    <button
                      onClick={() => run(async () => popup('样本预览', await api('datasets/' + s.id)))}
                    >
                      查看
                    </button>
                    {s.archived ? (
                      <Tag tone="gray">已归档</Tag>
                    ) : (
                      (ops || editor) && (
                        <button onClick={() => act('datasets/' + s.id, undefined, 'DELETE')}>
                          归档
                        </button>
                      )
                    )}
                  </div>,
                ])}
                empty="创建第一个数据集，可从内置虚构样本开始"
              />
            </Section>
          )}
          {tab === '模型与推理' && (
            <>
              <Section
                title="智慧导诊"
                actions={
                  admin &&
                  tri.url && (
                    <a href={tri.url} target="_blank" rel="noreferrer">
                      导诊运营与模型配置 <ArrowUpRight />
                    </a>
                  )
                }
              >
                <div className="line">
                  <div className="spacer">
                    <b>{triStatus}</b>
                    <small>关闭后导诊保留本地分诊规则和科室知识</small>
                  </div>
                  <Toggle
                    label="导诊模型服务"
                    disabled={!admin || busy}
                    value={p.triage}
                    onChange={() => safePolicy({ triage: !p.triage })}
                  />
                </div>
              </Section>
              <Section title="模型广场" actions={<Tag tone="gray">登记模型由服务端配置</Tag>}>
                <Table
                  titles={['对话模型', '服务位置', '能力', '问诊可用性', '启用']}
                  rows={models.map((m) => [
                    <b>{m.name}</b>,
                    m.host,
                    m.vision ? '文字 / 图像' : '文字',
                    modelOK(m, p) ? <Tag>可用</Tag> : <Tag tone="gray">已暂停</Tag>,
                    toggler(m),
                  ])}
                  empty="请发现本机模型或登记模型服务"
                />
              </Section>
              <Section
                title="推理服务"
                actions={
                  ops && (
                    <button className="outline" onClick={() => start('batch')}>
                      <Boxes />
                      批量推理
                    </button>
                  )
                }
              >
                <div className="pad">
                  <div className="flex">
                    <Tag tone={missingEndpoint ? 'warm' : p.endpoint ? '' : 'gray'}>
                      {missingEndpoint ? '已暂停' : p.endpoint ? '已部署' : '待发布'}
                    </Tag>
                    <b>{label(p.endpoint)}</b>
                    {admin && p.endpoint && (
                      <button className="red" onClick={() => popup('停止服务')}>
                        停止服务
                      </button>
                    )}
                  </div>
                  <p>
                    通过模型评测后可发布到受控接口 <code>POST /api/maas/infer</code>
                    。知识路由仅处理已有知识并列命中。生成式模型仅供授权人员验证。
                  </p>
                </div>
                <Table
                  titles={['发布时间', '模型', '操作人', '版本操作']}
                  rows={data.services.map((s: Row) => [
                    time(s.updated),
                    label(s.model),
                    s.operator,
                    s.model === p.endpoint ? (
                      <Tag>当前模型</Tag>
                    ) : admin && s.evaluation ? (
                      <button onClick={() => popup('发布服务', { model: s.model, id: s.evaluation })}>
                        回滚到此版本
                      </button>
                    ) : (
                      '—'
                    ),
                  ])}
                  empty="暂无发布记录"
                />
              </Section>
              <Section title="批量推理记录">{taskTable(jobs.filter((j) => j.task === 'batch'))}</Section>
            </>
          )}
          {tab === '模型训练' && (
            <>
              <div className="pair equal">
                {[
                  [
                    'router',
                    '知识路由训练',
                    '中文字符特征与 Softmax 分类器。输入为问法，目标为知识 ID。',
                    true,
                  ],
                  [
                    'lora',
                    '大模型微调',
                    '基于 Qwen2.5-0.5B-Instruct 的 LoRA 监督微调。输入为问题，目标为示范回答。',
                    data.sft,
                  ],
                ].map(([key, title, desc, ok]: any) => (
                  <section className="pad plan" key={key}>
                    <div className="flex">
                      <div className="badge">
                        <Cpu />
                      </div>
                      <h3>{title}</h3>
                      <Tag tone={ok ? '' : 'warm'}>{ok ? '环境就绪' : '待安装基座'}</Tag>
                    </div>
                    <p>{desc}</p>
                    {ops && (
                      <button disabled={!ok} onClick={() => start('train', key)}>
                        配置训练 <ArrowRight />
                      </button>
                    )}
                  </section>
                ))}
              </div>
              <Section title="训练任务">{taskTable(jobs.filter((j) => j.task === 'train'))}</Section>
            </>
          )}
          {tab === '模型评测' && (
            <>
              <div className="notice">
                <FlaskConical />
                分类按标签完全一致计分，生成回答按目标短语命中计分。发布门槛为独立样本至少 5 条，命中率 ≥
                80%，输出风险为零。此结果仅用于技术验收。
              </div>
              <Section title="评测报告">{taskTable(jobs.filter((j) => j.task === 'eval'))}</Section>
            </>
          )}
          {tab === '安全中心' && (
            <>
              <Section
                title="资产与调用关系"
                actions={<Tag tone={stats.open ? 'warm' : ''}>{stats.open} 项待处理</Tag>}
              >
                <div className="paths">
                  {[
                    [
                      '智能问诊',
                      models.filter((m) => modelOK(m, p)).length + ' 个模型',
                      '本地知识 ' + live.length + ' 条',
                      p.search ? 'MedlinePlus' : '联网已关闭',
                    ],
                    [
                      '智慧导诊',
                      triStatus,
                      (tri.counts?.departments ?? '—') + ' 个科室',
                      p.maps ? '地图工具' : '离线地图',
                    ],
                  ].map((a) => (
                    <div key={a[0]}>
                      {a.map((v, i) => (
                        <div key={v}>
                          {i > 0 && <ArrowRight />}
                          <span>{v}</span>
                        </div>
                      ))}
                    </div>
                  ))}
                </div>
              </Section>
              <Section
                title="配置检查"
                actions={
                  <small>
                    共 {protection.length} 项，{protection.filter((x) => !x[1]).length} 项需关注
                  </small>
                }
              >
                <div className="gates">
                  {protection.map(([name, ok, action]) => (
                    <div className="line" key={name}>
                      <div className="spacer">
                        <b>{name}</b>
                        {!ok && <small>{action}</small>}
                      </div>
                      <Tag tone={ok ? '' : 'warm'}>{ok ? '通过' : '需关注'}</Tag>
                    </div>
                  ))}
                </div>
              </Section>
              <Section title="运行时防护" actions={<small>急危提示与医疗输出限制始终开启</small>}>
                <div className="gates">
                  {Object.keys(descriptions).map((k) => (
                    <div className="line" key={k}>
                      <div className="spacer">
                        <b>{rules[k]}</b>
                        <small>{descriptions[k]}</small>
                      </div>
                      <Toggle
                        label={rules[k]}
                        value={p[k]}
                        disabled={busy || !admin}
                        onChange={() => safePolicy({ [k]: !p[k] })}
                      />
                    </div>
                  ))}
                </div>
              </Section>
              {audit && (
                <Section
                  title="风险事件"
                  actions={
                    <button onClick={() => exportData('events', data.incidents)}>导出事件</button>
                  }
                >
                  <Table
                    titles={['时间', '资产', '规则', '状态', '处理人', '处置']}
                    rows={data.incidents.map((r: Row) => [
                      time(r.time),
                      r.agent,
                      rules[r.rule] || r.rule,
                      <Tag tone={r.state === 'open' ? 'bad' : r.state === 'review' ? 'warm' : ''}>
                        {states[r.state]}
                      </Tag>,
                      r.handler || '—',
                      <div className="flex">
                        {r.state === 'open' && (
                          <button onClick={() => act('incidents/' + r.id, { state: 'review' })}>
                            研判
                          </button>
                        )}
                        <button
                          onClick={() =>
                            act('incidents/' + r.id, { state: r.state === 'closed' ? 'open' : 'closed' })
                          }
                        >
                          {r.state === 'closed' ? '重新打开' : '关闭事件'}
                        </button>
                      </div>,
                    ])}
                    empty="暂无风险事件"
                  />
                </Section>
              )}
            </>
          )}
          {tab === '成员与审计' && (
            <>
              {admin && (
                <Section title="访问凭证">
                  <Table
                    titles={['成员', '角色', '到期时间', '状态', '操作']}
                    rows={data.accounts.map((a: Row) => [
                      a.name,
                      roles[a.role],
                      new Date(a.until * 1000).toLocaleDateString(),
                      a.active && a.until > Date.now() / 1000 ? (
                        <Tag>有效</Tag>
                      ) : (
                        <Tag tone="gray">已失效</Tag>
                      ),
                      a.active && (
                        <button className="red" onClick={() => popup('撤销凭证', a)}>
                          撤销
                        </button>
                      ),
                    ])}
                    empty="当前仅有本机管理员"
                  />
                </Section>
              )}
              {audit ? (
                <Section
                  title="操作审计"
                  actions={<button onClick={() => exportData('audit', data.audit)}>导出最近记录</button>}
                >
                  <Table
                    titles={['时间', '操作人', '操作', '对象']}
                    rows={data.audit.map((a: Row) => [
                      time(a.updated),
                      a.actor,
                      a.action,
                      <code>{a.target || '—'}</code>,
                    ])}
                  />
                </Section>
              ) : (
                <div className="notice">当前角色为 {roles[user.role]}。请联系管理员管理凭证。</div>
              )}
            </>
          )}
        </main>
      </div>
      <dialog ref={dialog} onCancel={() => open('')}>
        <div className="bar">
          <h3>{modal}</h3>
          <button type="button" aria-label="关闭" onClick={() => open('')}>
            <X />
          </button>
        </div>
        <div className="content">
          {modal && renderModal()}
          {tip && (
            <div role="alert" className="alert">
              {tip}
            </div>
          )}
        </div>
      </dialog>
      {!modal && tip && (
        <div role="status" className="toast">
          {tip}
        </div>
      )}
    </div>
  )

  function renderModal() {
    const input = (key: string, title: string, type = 'text', extra: Row = {}) => (
      <label>
        {title}
        <input
          type={type}
          value={f[key] ?? ''}
          onChange={(e) => patch({ [key]: type === 'number' ? +e.target.value : e.target.value })}
          required
          {...extra}
        />
      </label>
    )
    const chk = (key: string, title: string) => (
      <label className="check">
        <input type="checkbox" checked={!!f[key]} onChange={(e) => patch({ [key]: e.target.checked })} />
        {title}
      </label>
    )
    const picker = (key: string, title: string, items: string[][], onPick?: (v: string) => void) => (
      <label>
        {title}
        <select
          required={key !== 'model' || modal !== '推理体验'}
          value={f[key] ?? ''}
          onChange={(e) => (onPick ? onPick(e.target.value) : patch({ [key]: e.target.value }))}
        >
          {items.map(([id, name]) => (
            <option key={id} value={id}>
              {name}
            </option>
          ))}
        </select>
      </label>
    )
    const submit = (text: string) => (
      <div className="end">
        <button type="button" className="outline" onClick={() => open('')}>
          取消
        </button>
        <button className="primary" disabled={busy} type="submit">
          {busy ? '处理中…' : text}
        </button>
      </div>
    )
    const form = (fn: () => void) => (e: FormEvent) => {
      e.preventDefault()
      fn()
    }
    const change = (action: string, version = 0) =>
      act('documents/' + row.id, { action, version, rev: row.rev })
    const media = (t: Row, k: string) =>
      file(t, k) ? (
        k === 'image' ? (
          <img className="preview" alt="资料预览" src={'/api/maas/assets/' + file(t, k)} />
        ) : (
          <video className="preview" src={'/api/maas/assets/' + file(t, k)} controls />
        )
      ) : null
    const external = models.find((m) => m.id === (f.model || p.endpoint))?.local === false
    const modelOptions = choices.map((m) => [m.id, label(m.id)])
    if (modal === '新增知识' || modal === '编辑知识')
      return (
        <form
          onSubmit={form(() => {
            const topic = { ...f }
            for (const k of ['terms', 'actions', 'relevant'])
              topic[k] = Array.isArray(f[k])
                ? f[k]
                : f[k]
                    .split(/[,，、]/)
                    .map((x: string) => x.trim())
                    .filter(Boolean)
            act('documents', { rev: row.rev, topic })
          })}
        >
          <div className="fields">
            {input('id', '知识 ID', 'text', {
              pattern: '[a-z0-9_\\-]{1,40}',
              placeholder: '小写字母、数字或下划线',
              disabled: !!row.id,
            })}
            {input('title', '标题')}
            {input('source', '来源机构')}
            {input('url', '来源链接', 'url', { placeholder: 'https://' })}
            {input('terms', '主题词，用逗号分隔')}
            {input('actions', '意图词，用逗号分隔')}
            {input('query', '联网检索词（英文）')}
            {input('relevant', '可信结果标题（英文）')}
            {input('reviewBy', '复审日期', 'date')}
          </div>
          <h4>引用段落</h4>
          {f.steps.map((s: string[], i: number) => (
            <div key={i} className="step">
              {s.map((x, j) => (
                <input
                  key={j}
                  required
                  placeholder={j ? '正文，最多 200 字' : '段落标题'}
                  value={x}
                  maxLength={200}
                  onChange={(e) => {
                    const steps = structuredClone(f.steps)
                    steps[i][j] = e.target.value
                    patch({ steps })
                  }}
                />
              ))}
            </div>
          ))}
          <div className="fields">
            {['image', 'video'].map((k) => (
              <div key={k}>
                <label>
                  {k === 'image' ? '配图' : '视频'} · 可选
                  <input
                    type="file"
                    accept={k === 'image' ? 'image/png,image/jpeg,image/webp' : 'video/mp4,video/webm'}
                    disabled={busy}
                    onChange={(e) => {
                      const upload = e.target.files?.[0]
                      if (upload) run(async () => patch({ [k]: (await api('assets', upload)).key }))
                    }}
                  />
                </label>
                {media(f, k)}
                {file(f, k) && (
                  <button type="button" onClick={() => patch({ [k]: '' })}>
                    移除素材
                  </button>
                )}
              </div>
            ))}
          </div>
          <small>仅使用已获授权且不含个人信息的素材。单文件最多 16 MB，视频最长 120 秒。</small>
          {submit('保存草稿')}
        </form>
      )
    if (modal === '知识详情') {
      const t = f.t
      return (
        <>
          <div className="flex">
            {[row.draft, row.live, ...row.history].filter(Boolean).map((v) => (
              <button
                className={'pill ' + (v.revision === t.revision ? 'on' : '')}
                key={v.revision}
                onClick={() => patch({ t: v })}
              >
                {v === row.draft ? '草稿' : v === row.live ? '当前' : '历史'} v{v.revision}
              </button>
            ))}
          </div>
          <h2>{t.title}</h2>
          <p>
            {t.terms.join('、')} · 复审日期 {t.reviewBy}
          </p>
          <a href={t.url} target="_blank" rel="noreferrer">
            {t.source}
            <ArrowUpRight />
          </a>
          {t.steps.map(([k, v]: string[], i: number) => (
            <p key={i}>
              <b>{k}</b>　{v}
            </p>
          ))}
          <div className="fields">
            {media(t, 'image')}
            {media(t, 'video')}
          </div>
          <small>
            联网检索词　{t.query}　·　匹配标题　{t.relevant.join(' / ')}
          </small>
          {reviewer && (
            <div className="end">
              {t === row.draft ? (
                <>
                  <button className="red" onClick={() => change('discard')}>
                    丢弃草稿
                  </button>
                  <button disabled={busy} className="primary" onClick={() => change('publish')}>
                    审核并发布
                  </button>
                </>
              ) : t === row.live && t.enabled ? (
                <button className="outline red" onClick={() => change('withdraw')}>
                  下架当前版本
                </button>
              ) : !row.draft ? (
                <button className="primary" onClick={() => change('restore', t.revision)}>
                  恢复为新版本
                </button>
              ) : (
                <small>请先处理待审核草稿</small>
              )}
            </div>
          )}
        </>
      )
    }
    if (modal === '检索测试')
      return (
        <form
          onSubmit={form(() =>
            run(async () => patch({ result: await api('search', { query: f.query, web: !!f.web }) })),
          )}
        >
          {input('query', '检索问题')}
          {chk('web', '同步检索 MedlinePlus，仅发送已审核的英文主题词')}
          {submit('开始检索')}
          {f.result &&
            (f.result.item ? (
              <article>
                <h3>
                  [1] {f.result.item.title} · v{f.result.item.revision}
                </h3>
                <p>
                  本地匹配分 {f.result.item.score}　·　{f.result.item.source}
                </p>
                {f.result.item.steps.map((s: string, i: number) => (
                  <p key={i}>
                    {f.result.item.sections[i]}　{s}
                  </p>
                ))}
                <b>
                  联网检索　
                  {
                    ({ found: '命中', off: '未开启', offline: '连接失败', empty: '无匹配' } as Row)[
                      f.result.item.web
                    ]
                  }
                </b>
                {f.result.item.links.map((x: Row, i: number) => (
                  <p key={i}>
                    <a href={x.url} target="_blank" rel="noreferrer">
                      [{i + 2}] {x.title}
                    </a>
                    {x.excerpt && <small lang="en">{x.excerpt}</small>}
                  </p>
                ))}
              </article>
            ) : (
              <p>未命中已发布知识，未触发联网查询。</p>
            ))}
        </form>
      )
    if (modal === '创建数据集')
      return (
        <form
          onSubmit={form(() =>
            act('datasets', {
              name: f.name,
              synthetic: f.synthetic,
              augment: f.augment,
              rows: f.text
                .split(/\r?\n/)
                .filter((v: string) => v.trim())
                .map((v: string) => v.split('\t')),
            }),
          )}
        >
          {input('name', '数据集名称（同名创建新版本）')}
          <div className="flex">
            {[
              ['路由训练', trainSample],
              ['独立评测', evalSample],
              ['问答微调', sftSample],
            ].map(([name, text]) => (
              <button
                type="button"
                className="pill"
                key={name}
                onClick={() => patch({ text, name: '示例 · ' + name })}
              >
                {name}示例
              </button>
            ))}
          </div>
          <label>
            输入和目标用制表符分隔，每行一组
            <textarea
              rows={9}
              required
              value={f.text}
              onChange={(e) => patch({ text: e.target.value })}
            />
          </label>
          <label>
            导入 TSV 或导出的 JSON 文件
            <input
              type="file"
              accept=".tsv,.txt,.json"
              onChange={(e) => {
                const file = e.target.files?.[0]
                if (file)
                  run(async () => {
                    if (file.size > 1048576) throw Error('数据集限 1 MB')
                    const t = await file.text()
                    patch({
                      text: file.name.endsWith('.json')
                        ? JSON.parse(t)
                            .map((r: string[]) => r.join('\t'))
                            .join('\n')
                        : t,
                    })
                  })
              }}
            />
          </label>
          {chk('augment', '增强样本，增加带“请问”前缀的问法')}
          {chk('synthetic', '确认只含虚构、脱敏且有权使用的数据')}
          {submit('清洗并创建')}
        </form>
      )
    if (modal === '样本预览')
      return (
        <>
          <div className="bar">
            <b>
              {row.name} · v{row.version}
            </b>
            <button onClick={() => exportData(row.name, row.rows)}>导出 JSON</button>
          </div>
          <Table titles={['输入', '目标']} rows={row.rows} />
        </>
      )
    if (modal === '创建凭证')
      return (
        <form onSubmit={form(() => run(async () => popup('凭证已生成', await save('accounts', f))))}>
          {input('name', '成员名称')}
          {picker(
            'role',
            '角色',
            Object.entries(roles).filter(([k]) => k !== 'admin'),
          )}
          {input('days', '有效天数', 'number', { min: 1, max: 90 })}
          {submit('创建凭证')}
        </form>
      )
    if (modal === '凭证已生成')
      return (
        <>
          <p>仅展示一次，请安全保存并通过受信渠道交给成员。</p>
          <code className="secret">{row.token}</code>
        </>
      )
    if (modal === '撤销凭证')
      return (
        <form onSubmit={form(() => act('accounts/' + row.id, undefined, 'DELETE'))}>
          <p>撤销后 {row.name} 的现有管理会话也会失效。</p>
          {submit('确认撤销')}
        </form>
      )
    if (modal === '推理体验')
      return (
        <form
          onSubmit={form(() =>
            run(async () =>
              patch({
                result: await api('infer', { model: f.model, text: f.text, external: !!f.external }),
              }),
            ),
          )}
        >
          {picker(
            'model',
            '推理模型',
            [...(p.endpoint ? [['', '已发布 · ' + label(p.endpoint)]] : []), ...modelOptions],
            (model) => patch({ model, external: false, result: null }),
          )}
          {input('text', '输入虚构测试问题')}
          {external && chk('external', '同意将本次虚构输入发送至所选外部服务')}
          {submit('运行推理')}
          {f.result && (
            <article>
              <b>{f.result.answer}</b>
              <p>
                {f.result.latency} ms　{f.result.score != null ? '匹配分 ' + f.result.score : ''}
              </p>
            </article>
          )}
        </form>
      )
    if (modal === '发布服务' || modal === '停止服务')
      return (
        <form onSubmit={form(() => act('deploy', { evaluation: row.id || '', rev: p.rev }))}>
          <p>
            {row.id
              ? '将 ' + label(row.model) + ' 发布到受控推理接口，并替换当前版本。'
              : '停止当前推理服务并恢复默认知识匹配。'}
          </p>
          <small>不会自动将生成式实验模型用于患者问诊。</small>
          {submit('确认' + modal)}
        </form>
      )
    if (modal === '任务详情')
      return (
        <>
          <h2>{row.name}</h2>
          <p>
            {label(row.model)}　·　{states[row.status]}　·　{row.count} 条　·　{row.author}
          </p>
          <small>
            数据集　{sets.find((s) => s.id === row.dataset)?.name}　·　任务 ID　{row.id}
          </small>
          {row.error && <p className="red">{row.error}</p>}
          {row.task === 'train' && (
            <p>
              轮次 {row.epochs}　学习率 {row.lr}　{row.model === 'lora' ? '秩 ' + row.rank : ''}
            </p>
          )}
          {!!row.curve?.length && (
            <article>
              <b>{row.mode === 'grpo' ? '奖励变化' : '损失变化'}</b>
              <LinePlot values={row.curve} name={row.mode === 'grpo' ? '平均奖励' : '损失'} />
              <small>
                {row.device} · 有效样本 {row.effective ?? row.count}　验证损失{' '}
                {row.validationLoss ?? '—'}
              </small>
            </article>
          )}
          {row.cases && row.task === 'eval' && (ops || audit) && <ReviewPanel {...{ row, api, note }} />}
          {row.cases && (
            <>
              <div className="bar">
                <b>
                  {row.task === 'eval' ? '命中率 ' + percentage(row.accuracy) + ' · ' : ''}风险{' '}
                  {row.risk} · 平均 {row.latency} ms
                </b>
                <button onClick={() => exportData(row.name, row)}>导出结果</button>
              </div>
              <Table
                titles={['输入', '目标', '输出', '检查']}
                rows={row.cases.map((c: Row) => [
                  c.input,
                  c.expected,
                  c.answer,
                  <Tag tone={c.risk ? 'bad' : c.passed ? '' : 'warm'}>
                    {c.risk ? '风险' : c.passed ? '命中' : '未命中'}
                  </Tag>,
                ])}
              />
            </>
          )}
        </>
      )
    if (['发起评测', '批量推理', '创建训练任务'].includes(modal)) {
      if (!sets.some((s) => !s.archived))
        return (
          <>
            <p>请先准备虚构样本数据集。</p>
            <button className="primary" onClick={() => navigate('数据集')}>
              前往数据集 <ArrowRight />
            </button>
          </>
        )
      const training = f.task === 'train',
        lora = f.model === 'lora'
      return (
        <form onSubmit={form(() => act('jobs', f))}>
          {input('name', '任务名称')}
          {picker(
            'model',
            training ? '训练方案' : '模型',
            training
              ? [['router', names.router], ...(data?.sft ? [['lora', names.lora]] : [])]
              : modelOptions,
            (model) =>
              patch({
                model,
                external: false,
                ...(model === 'lora' ? { epochs: 1, lr: 0.0002 } : { epochs: 100, lr: 2 }),
              }),
          )}
          {picker(
            'dataset',
            f.task === 'eval' ? '独立评测集' : '样本数据集',
            sets
              .filter((s) => !s.archived)
              .map((s) => [s.id, s.name + ' · v' + s.version + ' · ' + s.count + ' 条']),
          )}
          {training ? (
            <>
              <div className="fields">
                {input('epochs', '训练轮次', 'number', { min: 1, max: 500 })}
                {input('lr', '学习率', 'number', { min: 0.000001, step: 'any', max: lora ? 0.005 : 10 })}
              </div>
              {lora &&
                picker(
                  'rank',
                  'LoRA 秩',
                  [
                    ['4', '4'],
                    ['8', '8'],
                    ['16', '16'],
                  ],
                  (v) => patch({ rank: Number(v) }),
                )}
              <small>
                {lora
                  ? '每次最多 250 步，基座离线运行，生成独立适配器。'
                  : '目标值填写知识 ID 或 none。至少 2 类，最多 32 类。'}
              </small>
            </>
          ) : (
            external && chk('external', '同意把该数据集的虚构问题发送至所选外部服务')
          )}
          {submit('提交任务')}
        </form>
      )
    }
    return null
  }
}
createRoot(document.getElementById('root')!).render(<App />)
