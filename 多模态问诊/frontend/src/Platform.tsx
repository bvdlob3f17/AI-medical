import { useState, useEffect, useRef, type ReactNode } from 'react'
import {
  ChartNoAxesCombined,
  MonitorUp,
  Box,
  KeyRound,
  ChartColumn,
  Wallet,
  Network,
  WandSparkles,
  Boxes,
  ListFilter,
  FolderClosed,
  MessagesSquare,
  NotebookPen,
  Activity,
  LayoutGrid,
  Copy,
  RefreshCw,
  Plus,
  Check,
  ChevronDown,
  X,
  ArrowUpRight,
  Send,
  ShieldCheck,
  Server,
  Cloud,
  Braces,
  Database,
  Play,
  FileDown,
  ChevronRight,
  BrainCircuit,
} from 'lucide-react'
import { Table, ConfigProvider } from 'antd'
import zhCN from 'antd/locale/zh_CN'
export const serviceNav = [
  ['实时推理', ChartNoAxesCombined, ''],
  ['批量推理', MonitorUp, ''],
  ['模型体验', Box, ''],
  ['API Key 管理', KeyRound, ''],
  ['用量统计', ChartColumn, ''],
  ['账户服务', Wallet, ''],
] as const
export const trainNav = [
  ['零代码精调', Network, ''],
  ['自有模型托管', WandSparkles, ''],
  ['我的模型', Boxes, ''],
  ['数据清洗与增强', ListFilter, ''],
  ['数据集', FolderClosed, ''],
  ['问答对抽取', MessagesSquare, ''],
  ['Prompt 工程', NotebookPen, ''],
  ['模型评测', Activity, ''],
] as const
export const Plaza = ['模型广场', LayoutGrid, ''] as const
type Row = Record<string, any>
type Props = {
  data: Row
  tab: string
  api: (path: string, body?: any) => Promise<Row>
  reload: () => Promise<any>
  note: (s: string) => void
  go: (t: string, id?: string) => void
  taskTable: (rows: Row[]) => ReactNode
  start: (task: string, id?: string, dataset?: string) => void
  picked: string
}
const labels: Row = {
  chat: 'OpenAI Chat',
  responses: 'OpenAI Responses',
  messages: 'Anthropic Messages',
  weights: '本地权重',
  embedding: 'Embedding',
  rerank: 'Rerank',
  api: '开放 API',
  consult: '智能问诊',
  triage: '智慧导诊',
  validating: '排队中',
  in_progress: '执行中',
  completed: '已完成',
  failed: '失败',
  cancelled: '已取消',
  sft: 'SFT',
  pretrain: 'Post-pretrain',
  grpo: 'RL · GRPO',
}
const date = (v: number) => new Date(v * 1000).toLocaleString('zh-CN', { hour12: false })
const paths: Row = {
  文本生成: [
    ['OpenAI_Chat', '/v2/chat/completions'],
    ['OpenAI_Response', '/v1/responses'],
    ['Anthropic', '/anthropic/v1/messages'],
  ],
  文本向量: [['Embeddings', '/v1/embeddings']],
  文本重排: [['Rerank', '/v1/rerank']],
}
const about: Row = {
  模型广场: '管理本地和外部模型，测试连接后按用途发布。',
  实时推理: '查看并管理各模型的推理服务，包含 API 调用、精调模型和托管模型。',
  批量推理: '上传 JSONL 或选择现有数据集，跟踪每条请求并导出结果。',
  模型体验: '用虚构样本对比模型的多轮回答，图片和视频抽帧仅发送至所选模型。',
  'API Key 管理': '按模型分配调用权限。密钥仅在创建或轮换时显示一次。',
  用量统计: '本月网关调用数据。未返回用量的服务按字节估算 Token。',
  账户服务: '设置内部核算单价和月度限额，达到预算后拦截新请求。',
  自有模型托管: '导入本机 safetensors 权重，或挂接已启动的推理服务。权重按请求加载，空闲时释放。',
  我的模型: '查看模型版本、发布范围和变更历史。',
  问答对抽取: '从已发布知识或文档抽取候选问答，经人工核对后保存为新版本。',
  数据清洗与增强: '对原始数据去空、去重和检查冲突，确认后生成独立版本。',
  'Prompt 工程': '用双花括号标记变量，预览、测试并发布提示词版本。',
}
const download = (name: string, text: string) => {
  const a = document.createElement('a'),
    url = URL.createObjectURL(new Blob([text], { type: 'text/plain;charset=utf-8' }))
  a.href = url
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
export function LinePlot({ values, name, ticks }: { values: number[]; name: string; ticks?: string[] }) {
  const node = useRef<HTMLDivElement>(null)
  useEffect(() => {
    let closed = false,
      dispose = () => {}
    import('./plot').then(({ draw }) => {
      if (!closed && node.current) dispose = draw(node.current, values, name, ticks)
    })
    return () => {
      closed = true
      dispose()
    }
  }, [values, name, ticks])
  return <div ref={node} style={{ height: 210, width: '100%' }} />
}
export function ReviewPanel({ row, api, note }: Row) {
  const [index, set] = useState(0),
    [scores, save] = useState<Row>(row.reviews || {})
  return (
    <details>
      <summary>
        人工复核 · 已评 {Object.keys(scores).length}/{row.cases.length}
      </summary>
      <select value={index} onChange={(e) => set(+e.target.value)}>
        {row.cases.map((r: Row, i: number) => (
          <option key={i} value={i}>
            {i + 1}. {r.input}
          </option>
        ))}
      </select>
      <p>{row.cases[index].answer}</p>
      <div className="flex" key={index}>
        <select aria-label="评分" defaultValue={scores[index]?.score || 5}>
          {[5, 4, 3, 2, 1].map((v) => (
            <option key={v} value={v}>
              {v} 分
            </option>
          ))}
        </select>
        <input maxLength={300} placeholder="复核意见" defaultValue={scores[index]?.note} />
        <button
          type="button"
          onClick={(e) => {
            const text = e.currentTarget.previousElementSibling as HTMLInputElement
            api('review/' + row.id, {
              index,
              note: text.value,
              score: +(text.previousElementSibling as HTMLSelectElement).value,
            })
              .then((r: Row) => {
                save(r.reviews)
                note('复核已保存')
              })
              .catch((e: Error) => note(e.message))
          }}
        >
          保存评分
        </button>
      </div>
    </details>
  )
}
function Grid({ cols, rows }: { cols: string[]; rows: ReactNode[][] }) {
  return (
    <Table
      className="progrid"
      rowKey="key"
      dataSource={rows.map((r, i) => ({ key: i, r }))}
      columns={cols.map((title, i) => ({
        title,
        key: i,
        render: (_: unknown, o: { r: ReactNode[] }) => o.r[i],
      }))}
      scroll={{ x: 'max-content' }}
      pagination={{ defaultPageSize: 10, showSizeChanger: true, showTotal: (n) => '共 ' + n + ' 条' }}
    />
  )
}
function Pane({
  title,
  children,
  actions,
}: {
  title?: string
  children?: ReactNode
  actions?: ReactNode
}) {
  return (
    <section className="pane">
      {(title || actions) && (
        <div className="bar">
          <h3>{title}</h3>
          <div className="flex">{actions}</div>
        </div>
      )}
      {children}
    </section>
  )
}
function flag(label: string, checked: boolean, change: (v: boolean) => void, disabled = false) {
  return (
    <label className="tick" key={label}>
      <input
        type="checkbox"
        checked={!!checked}
        disabled={disabled}
        onChange={(e) => change(e.target.checked)}
      />
      {label}
    </label>
  )
}
const multi = (ids: string[], id: string) =>
  ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]
const isText = (m: Row) => !['embedding', 'rerank'].includes(m.protocol)
const source = (m: Row) => (m.task ? '精调模型' : m.local ? '托管模型' : 'API 调用')
const category = (m: Row) =>
  isText(m) ? '文本生成' : m.protocol === 'embedding' ? '文本向量' : '文本重排'
const money = (v: number) => '¥ ' + v.toFixed(8)
const newModel = { name: '', protocol: 'chat', endpoint: '', bundle: '', vision: false, token: '' }
const blankKey = { name: '', models: [], days: 30, rpm: 30, tpm: 100000, parallel: 2, quota: 0 }
const defaults = {
  name: '',
  mode: 'sft',
  method: 'merge',
  dataset: '',
  validation: '',
  note: '',
  lr: 0.0001,
  epochs: 3,
  rank: 8,
  alpha: 16,
  dropout: 0.05,
  context: 384,
  batchSize: 1,
  accumulation: 1,
  warmup: 0,
  saveEvery: 0,
  reward: 'similar',
  groupSize: 4,
}
export function Platform(props: Props) {
  const { data, tab, api, reload, note, go, taskTable, start, picked } = props,
    c = data.console,
    admin = data.user.role === 'admin',
    ops = admin || data.user.role === 'operator'
  const [query, search] = useState(''),
    [filter, choose] = useState(''),
    [kind, sort] = useState(''),
    [section, change] = useState('文本生成'),
    [modal, show] = useState(''),
    [f, fill] = useState<Row>({}),
    [busy, wait] = useState(false),
    [error, warn] = useState(''),
    [external, agree] = useState(false),
    [mid, pick] = useState(picked),
    [selected, select] = useState<string[]>([]),
    [ds, setDs] = useState(''),
    [train, configure] = useState<Row>(defaults),
    [budget, price] = useState<Row>(c.billing),
    [file, upload] = useState<File>(),
    [extra, expand] = useState(false)
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    if (modal) dialog.current?.showModal()
    else {
      dialog.current?.close()
      fill({})
    }
  }, [modal])
  const patch = (v: Row) => fill((prev) => ({ ...prev, ...v }))
  const popup = (title: string, form: Row = {}) => {
    warn('')
    fill(form)
    show(title)
  }
  const run = async (fn: () => Promise<unknown>, msg = '', refresh = true) => {
    if (busy) return
    wait(true)
    warn('')
    try {
      await fn()
      if (refresh) await reload()
      if (msg) note(msg)
    } catch (e: any) {
      warn(e.message)
    } finally {
      wait(false)
    }
  }
  const act = (path: string, body: Row, msg = '操作已完成') =>
    run(async () => {
      await api(path, body)
      show('')
    }, msg)
  const copy = (value: string) =>
    navigator.clipboard
      .writeText(value)
      .then(() => note('已复制'))
      .catch(() => warn('请选中文字后复制'))
  const custom: Row[] = c.providers,
    jobs: Row[] = data.jobs,
    sets: Row[] = data.datasets.filter((s: Row) => !s.archived),
    trained = jobs.filter((j) => j.task === 'train' && j.status === 'done' && j.model !== 'router')
  const all: Row[] = [...custom, ...data.models, ...trained],
    ready = (m: Row) =>
      m.enabled !== false &&
      !data.policy.disabled.includes(m.id) &&
      (m.local || m.task || data.policy.cloud)
  const usable = all.filter(ready),
    chats = usable.filter(isText),
    find = (id: string) => all.find((m) => m.id === id),
    label = (id: string) => find(id)?.name || id,
    route = (id: string) =>
      c.routes.find((r: Row) => r.model === id) || {
        targets: data.models.some((m: Row) => m.id === id) ? ['consult'] : [],
      }
  const results = all.filter(
    (m) =>
      (m.name + ' ' + m.id + ' ' + (m.host || '')).toLowerCase().includes(query.toLowerCase()) &&
      (!kind || category(m) === kind) &&
      (!filter || source(m) === filter),
  )
  const fields = (key: string, title: string, type = 'text', min = 1, max = 1e9) => (
    <label key={key}>
      {title}
      <input
        type={type}
        autoComplete="off"
        min={min}
        max={max}
        value={f[key] ?? ''}
        onChange={(e) => patch({ [key]: type === 'number' ? +e.target.value : e.target.value })}
      />
    </label>
  )
  const opts = (list: Row[]) =>
    list.map((m) => (
      <option key={m.id} value={m.id}>
        {m.name} · {m.id.slice(0, 6)}
      </option>
    ))
  const datasets = (v: string, set: (s: string) => void, placeholder = '请选择数据集') => (
    <select aria-label={placeholder} value={v} onChange={(e) => set(e.target.value)}>
      <option value="">{placeholder}</option>
      {sets.map((m) => (
        <option key={m.id} value={m.id}>
          {m.name} · v{m.version} · {m.count} 条
        </option>
      ))}
    </select>
  )
  const consent = flag('仅使用虚构数据，允许本次向所选外部模型发送', external, agree)
  const connect = (m: Row = newModel, duplicate = false) =>
    popup(m.id && !duplicate ? '编辑模型' : '自主接入模型', {
      ...newModel,
      name: m.name,
      protocol: m.protocol || 'chat',
      endpoint: m.endpoint || '',
      bundle: m.bundle || '',
      vision: !!m.vision,
      ...(m.id && !duplicate ? { id: m.id, rev: m.rev } : {}),
    })
  const operate = (m: Row, action: string) => {
    const outbound = !m.local && ['start', 'test', 'restart'].includes(action)
    if (
      (outbound || ['stop', 'delete'].includes(action)) &&
      !confirm(
        outbound
          ? '将向 ' + m.host + ' 发送一次虚构连接测试，可能产生调用费用。继续？'
          : action === 'delete'
            ? '移除模型配置与发布关系？本地权重会保留。'
            : '停止服务并撤回各渠道发布？',
      )
    )
      return
    run(async () => {
      const r = await api('providers/' + m.id, { action, rev: m.rev, external: outbound })
      if (r.verified === false && action !== 'stop') warn(r.message)
      else note(action === 'test' ? '连接通过，可启用服务' : '操作成功')
    })
  }
  const tools = (m: Row) => (
    <div className="flex">
      {admin && m.protocol && (
        <>
          <button onClick={() => operate(m, 'test')}>测试</button>
          <button onClick={() => operate(m, m.enabled ? 'stop' : 'start')}>
            {m.enabled ? '停用' : '启用'}
          </button>
          {m.enabled && <button onClick={() => operate(m, 'restart')}>重启</button>}
          <button onClick={() => connect(m)}>编辑</button>
          <button onClick={() => connect(m, true)}>复制</button>
          <button className="danger" onClick={() => operate(m, 'delete')}>
            删除
          </button>
        </>
      )}
      {isText(m) && ops && ready(m) && <button onClick={() => go('模型体验', m.id)}>体验</button>}
      {admin && (
        <button
          onClick={() =>
            popup('发布管理', {
              model: m.id,
              targets: route(m.id).targets,
              evaluation: route(m.id).evaluation || '',
              confirm: false,
            })
          }
        >
          发布管理
        </button>
      )}
    </div>
  )
  const add = admin && (
    <button className="primary" onClick={() => connect()}>
      <Plus />
      自主接入模型
    </button>
  )
  const refresh = (
    <button className="outline" onClick={() => run(reload, '已刷新', false)}>
      <RefreshCw />
      刷新
    </button>
  )
  const filters = (
    <div className="flex filters">
      <label>
        模型分类
        <select value={kind} onChange={(e) => sort(e.target.value)}>
          <option value="">全部分类</option>
          {Object.keys(paths).map((k) => (
            <option key={k}>{k}</option>
          ))}
        </select>
      </label>
      <label>
        模型来源
        <select value={filter} onChange={(e) => choose(e.target.value)}>
          <option value="">全部类型</option>
          {['API 调用', '精调模型', '托管模型'].map((k) => (
            <option key={k}>{k}</option>
          ))}
        </select>
      </label>
      <div className="spacer" />
      <input
        type="search"
        placeholder="搜索服务名称或 modelId"
        value={query}
        onChange={(e) => search(e.target.value)}
      />
      {refresh}
    </div>
  )
  const newKey = () => popup('创建 API Key', blankKey)
  const issue = (body: Row, path = 'keys') =>
    run(async () => {
      const r = await api(path, body)
      popup('保存 API Key', { value: r.value })
    })
  const usage: Row[] = c.usage.filter((u: Row) => !mid || u.model === mid),
    sum = (list: Row[], k: string) => list.reduce((s, i) => s + (i[k] || 0), 0),
    totals: Row[] = Object.values(c.summary || {}),
    scope: Row[] = mid ? [c.summary?.[mid]].filter(Boolean) : totals,
    spent = sum(totals,'cost'),
    perf = c.runtime?.timings || {}
  const advance = (p: Row) => configure((v) => ({ ...v, ...p }))
  const numeric = (k: string, t: string, min: number, max: number, step = 1) => (
    <label key={k}>
      {t}
      <div className="range">
        <input
          type="range"
          min={min}
          max={max}
          step={step}
          value={train[k]}
          onChange={(e) => advance({ [k]: +e.target.value })}
        />
        <input
          type="number"
          min={min}
          max={max}
          step={step}
          value={train[k]}
          onChange={(e) => advance({ [k]: +e.target.value })}
        />
      </div>
    </label>
  )
  const quantity = (sets.find((s) => s.id === train.dataset)?.count || 0) * train.epochs
  const Icon = [...serviceNav, ...trainNav, Plaza].find(([n]) => n === tab)?.[1] || Box
  const externalModel = chats.some((m) => !m.local && !m.task && selected.includes(m.id))
  const example = (m: string) =>
    JSON.stringify({
      custom_id: 'case-001',
      method: 'POST',
      url: '/v1/chat/completions',
      body: {
        model: m || 'modelId',
        messages: [{ role: 'user', content: '请回复连接成功' }],
        max_tokens: 128,
      },
    })
  const head = about[tab] && (
    <div className="hero">
      <div>
        <h1>
          <Icon />
          {tab}
        </h1>
        <p>
          {about[tab]}{' '}
          {tab === '实时推理' && (
            <button onClick={() => popup('接口文档', { model: usable[0]?.id })}>
              接口文档 <ArrowUpRight />
            </button>
          )}
        </p>
      </div>
      {tab === '模型广场' ? (
        add
      ) : tab === 'API Key 管理' && admin ? (
        <button className="primary" onClick={newKey}>
          <Plus />
          创建 API Key
        </button>
      ) : null}
    </div>
  )
  return (
    <ConfigProvider
      locale={zhCN}
      theme={{ token: { colorPrimary: '#6055ed', borderRadius: 8, fontSize: 14 } }}
    >
      <div className="platform">
        {head}
        {error && !modal && (
          <div className="warning" role="alert">
            {error}
            <button onClick={() => warn('')}>
              <X />
            </button>
          </div>
        )}
        {busy && (
          <div className="working" role="status">
            正在处理，请稍候…
          </div>
        )}
        {tab === '模型广场' && (
          <>
            <Pane>{filters}</Pane>
            <div className="gallery">
              {results.map((m) => (
                <section key={m.id} className="pane model">
                  <div className="flex">
                    <div className="modelIcon">{m.local || m.task ? <Server /> : <Cloud />}</div>
                    <div>
                      <h3>{m.name}</h3>
                      <small>
                        {m.host || '本地训练'} · {labels[m.protocol] || source(m)}
                      </small>
                    </div>
                  </div>
                  <div className="flex">
                    <span className={ready(m) ? 'good' : 'muted'}>
                      {ready(m) ? '已启用' : m.verified === false ? '待测试' : '已停用'}
                    </span>
                    {category(m)}
                    {m.vision ? ' · 视觉' : ''}
                    {m.protected && <ShieldCheck />}
                  </div>
                  <small>
                    {m.message || (m.protocol ? '修改配置后须重新测试' : '通过配置文件或训练产物管理')}
                  </small>
                  {tools(m)}
                </section>
              ))}
            </div>
            {!results.length && <Pane>暂无匹配模型，请调整筛选条件或自主接入。</Pane>}
            <Pane
              title="更多接入方式"
              actions={
                <>
                  <button onClick={() => go('自有模型托管')}>导入权重</button>
                  <button onClick={() => go('模型与推理')}>
                    自动发现 Ollama 与管理已有配置 <ChevronRight />
                  </button>
                </>
              }
            />
          </>
        )}
        {tab === '实时推理' && (
          <>
            <div className="endpoints">
              <div className="flex">
                <Braces />
                <select aria-label="接口类型" value={section} onChange={(e) => change(e.target.value)}>
                  {Object.keys(paths).map((k) => (
                    <option key={k}>{k}</option>
                  ))}
                </select>{' '}
                · 通用接口地址
              </div>
              <div>
                {paths[section].map(([k, url]: string[]) => (
                  <div key={k}>
                    <code>{k}</code>
                    <code>{location.origin + url}</code>
                    <button title="复制接口地址" onClick={() => copy(location.origin + url)}>
                      <Copy />
                    </button>
                  </div>
                ))}
              </div>
            </div>
            <Pane>
              <div className="flex serviceFilters">
                {filters}
                <button className="outline" onClick={() => go('用量统计')}>
                  <ChartColumn />
                  用量查询
                </button>
                {admin && (
                  <button className="outline" onClick={() => go('API Key 管理')}>
                    <KeyRound />
                    查看 API Key
                  </button>
                )}
              </div>
              <Grid
                cols={['服务名称', 'modelId', '服务类型', '默认速率限制', '操作']}
                rows={results.map((m) => {
                  const keys = c.keys.filter(
                    (k: Row) => k.enabled && k.until > Date.now() / 1000 && k.models.includes(m.id),
                  )
                  return [
                    <>
                      <b>{m.name}</b>
                      <small>
                        {!ready(m)
                          ? '未启用'
                          : route(m.id).targets.includes('api')
                            ? 'API 已发布' + (admin ? ' · ' + keys.length + ' 个 Key' : '')
                            : '未发布 API'}
                      </small>
                    </>,
                    <button title={m.id} onClick={() => copy(m.id)}>
                      {m.id.slice(0, 12)}… <Copy />
                    </button>,
                    <span className="chip">{source(m)}</span>,
                    keys.length ? 'TPM ' + keys.map((k: Row) => k.tpm).join(' / ') : '按 Key 设置',
                    <div className="flex">
                      {isText(m) && ops && (
                        <button disabled={!ready(m)} onClick={() => go('模型体验', m.id)}>
                          体验
                        </button>
                      )}
                      <button onClick={() => popup('接口文档', { model: m.id })}>API 调用</button>
                      {admin && (
                        <button
                          onClick={() =>
                            popup('发布管理', {
                              model: m.id,
                              targets: route(m.id).targets,
                              evaluation: route(m.id).evaluation || '',
                            })
                          }
                        >
                          发布管理
                        </button>
                      )}
                    </div>,
                  ]
                })}
              />
              <button onClick={() => go('模型广场')}>
                前往模型广场接入模型 <ChevronRight />
              </button>
            </Pane>
          </>
        )}

        {tab === 'API Key 管理' && (
          <Pane>
            {!admin ? (
              '仅管理员可以管理密钥'
            ) : (
              <>
                <Grid
                  cols={['名称', '密钥', '模型权限', 'RPM / TPM / 并发', '月限额', '有效期至', '操作']}
                  rows={c.keys.map((r: Row) => [
                    r.name,
                    r.masked,
                    r.models.map(label).join('、'),
                    [r.rpm, r.tpm, r.parallel].join(' / '),
                    r.quota || '不限',
                    date(r.until),
                    !r.enabled ? (
                      '已撤销'
                    ) : r.until < Date.now() / 1000 ? (
                      '已过期'
                    ) : (
                      <div className="flex">
                        <button
                          onClick={() =>
                            confirm('轮换后旧 Key 将立即失效，继续？') &&
                            issue({}, 'keys/' + r.id + '/rotate')
                          }
                        >
                          轮换
                        </button>
                        <button
                          className="danger"
                          onClick={() =>
                            confirm('立即撤销此 Key？') && act('keys/' + r.id + '/revoke', {})
                          }
                        >
                          撤销
                        </button>
                      </div>
                    ),
                  ])}
                />
                <button onClick={() => go('实时推理')}>
                  前往实时推理发布 API 权限 <ChevronRight />
                </button>
              </>
            )}
          </Pane>
        )}
        {tab === '账户服务' && (
          <Pane
            title="月度预算与模型费率"
            actions={<button onClick={() => go('用量统计')}>查看用量</button>}
          >
            <div className="twos">
              <label>
                月预算（元，0 不限）
                <input
                  type="number"
                  min={0}
                  value={budget.budget}
                  onChange={(e) => price({ ...budget, budget: +e.target.value })}
                />
              </label>
              <label>
                预警阈值（%）
                <input
                  type="number"
                  min={1}
                  max={100}
                  value={budget.alert}
                  onChange={(e) => price({ ...budget, alert: +e.target.value })}
                />
              </label>
            </div>
            <p>本月累计 {money(spent)} · 仅用于内部核算，未设置单价的模型按 0 元计算。不会自动扣费。</p>
            {!!budget.budget && spent * 100 >= budget.budget * budget.alert && (
              <div className="warning">本月累计用量已达到预警阈值</div>
            )}
            <Grid
              cols={['模型 · 元 / 百万 Token', '普通输入', '输出', '缓存读取', '缓存写入']}
              rows={all.map((m) => [
                m.name,
                ...[0, 1, 2, 3].map((i) => (
                  <input
                    aria-label={m.name + ['输入','输出','缓存读取','缓存写入'][i]}
                    type="number"
                    min={0}
                    step="any"
                    disabled={!admin}
                    value={budget.prices[m.id]?.[i] ?? (i>1 ? budget.prices[m.id]?.[0] ?? 0 : 0)}
                    onChange={(e) => {
                      const v = [...(budget.prices[m.id] || [0, 0])]
                      if(i>1 && v.length===2) v.push(v[0],v[0])
                      v[i] = +e.target.value
                      price({ ...budget, prices: { ...budget.prices, [m.id]: v } })
                    }}
                  />
                )),
              ])}
            />
            {admin && (
              <button
                className="primary"
                onClick={() =>
                  act(
                    'billing',
                    { prices: budget.prices, budget: budget.budget, alert: budget.alert },
                    '费率将在下次请求生效',
                  )
                }
              >
                保存预算和费率
              </button>
            )}
          </Pane>
        )}
        {tab === '用量统计' && (
          <>
            <Pane
              title="本月调用概况"
              actions={
                <>
                  <select value={mid} onChange={(e) => pick(e.target.value)}>
                    <option value="">全部模型</option>
                    {opts(all)}
                  </select>
                  {refresh}
                  <button
                    className="outline"
                    onClick={() =>
                      download(
                        'usage.csv',
                        '\uFEFF时间,模型,调用方,状态,输入,输出,缓存读,缓存写,是否估算,耗时毫秒,费用,其中推理Token,首片段毫秒\n' +
                          usage
                            .map((r) =>
                              [
                                date(r.stamp),
                                r.model,
                                r.caller,
                                r.status,
                                r.input,
                                r.output,
                                r.cached, r.cacheWrite,
                                r.estimated,
                                r.latency,
                                r.cost,
                                r.reasoning,
                                r.first,
                              ].join(','),
                            )
                            .join('\n'),
                      )
                    }
                  >
                    <FileDown />
                    导出 CSV
                  </button>
                </>
              }
            >
              <div className="numbers">
                {[
                  ['请求数', sum(scope,'calls')],
                  ['Token 合计', sum(scope, 'tokens')],['缓存命中 Token',sum(scope,'cached')],
                  [
                    '近期 P95 耗时',
                    usage.length
                      ? usage.map((x) => x.latency || 0).sort((a, b) => a - b)[
                          Math.ceil(usage.length * 0.95) - 1
                        ] + ' ms'
                      : '—',
                  ],
                  ['核算费用', money(sum(scope, 'cost'))],
                ].map(([k, v]) => (
                  <div key={k}>
                    {k}
                    <strong>{v}</strong>
                  </div>
                ))}
              </div>
              <LinePlot
                name="近期明细中的每日 Token"
                values={Array.from({ length: new Date().getDate() }, (_, i) =>
                  sum(
                    usage.filter((x) => new Date(x.stamp * 1000).getDate() === i + 1),
                    'tokens',
                  ),
                )}
              />
            </Pane>
            <Pane title="实时运行状态 · 当前问诊节点">
            <p>每项保留最近 1,024 次观测。问诊首字含本地回复。模型首句从发起推理计时，只统计通过检查并流式发出的首段正文。</p>
            <div className="numbers">{[
              ['处理中',sum(Object.values(c.runtime?.active||{}).map(v=>({n:v})),'n')+' / '+(c.runtime?.capacity??'—')],
              ['熔断中', c.runtime?.circuits?.open || 0],
              ['上游重试', c.runtime?.counters?.retries || 0],
              ['限额拦截', c.runtime?.counters?.quota_denied || 0],
            ].map(([key,value])=><div key={key}>{key}<strong>{value}</strong></div>)}</div>
            <Grid cols={['阶段','样本数','P50 ms','P95 ms','P99 ms']} rows={
              [['visible_ttft','问诊正文首字'],['model_first','模型首片段'],['model_sentence','模型首句'],['model_answer','模型正文完成'],['retrieval','本地知识检索'],['turn','问诊全程'],['read','数据查询']].map(([k,n])=>[n,perf[k]?.n??0,perf[k]?.p50??'—',perf[k]?.p95??'—',perf[k]?.p99??'—'])
            }/>
            </Pane>
            <Pane title="调用明细">
            <p>明细、导出及耗时分位取全平台本月最近 500 次调用。进行中显示预占费用，以供应商账单为准。推理 Token 已计入输出，未上报显示为「—」。</p>
              <Grid
                cols={['时间', '模型', '来源', '状态', '输入 / 输出', '其中推理', '缓存读 / 写', '首片段 / 总耗时 ms', '费用']}
                rows={usage.map((r) => [
                  date(r.stamp),
                  label(r.model),
                  c.keys.find((k: Row) => k.id === r.caller)?.name || r.caller,
                  r.status,
                  (r.estimated ? '约 ' : '') + (r.input ?? '—') + ' / ' + (r.output ?? '—'),
                  r.reasoning ?? '—',
                  (r.cached ?? 0)+' / '+(r.cacheWrite ?? 0),
                  (r.first ?? '—') + ' / ' + (r.latency ?? '—'),
                  money(r.cost),
                ])}
              />
            </Pane>
          </>
        )}
        {tab === '批量推理' && (
          <>
            <Pane
              title="新建批量任务"
              actions={
                <button onClick={() => download('batch.jsonl', example(mid || chats[0]?.id))}>
                  下载 JSONL 模板
                </button>
              }
            >
              <div className="twos">
                <label>
                  JSONL 请求文件
                  <input type="file" accept=".jsonl" onChange={(e) => upload(e.target.files?.[0])} />
                </label>
                <label>或使用数据集{datasets(ds, setDs)}</label>
              </div>
              <p>每批最多 100 条，每行使用唯一 custom_id。上传文件时以文件中的 modelId 为准。</p>
              <div className="bar">
                {consent}
                <button
                  className="primary"
                  disabled={!ops || busy || (!file && !ds)}
                  onClick={() =>
                    file
                      ? run(async () => {
                          await api('batches?external=' + external, file)
                        }, '已提交批量推理')
                      : start('batch', '', ds)
                  }
                >
                  {file ? '提交文件' : '配置数据集推理'}
                </button>
              </div>
            </Pane>
            <Pane title="文件任务" actions={refresh}>
              <Grid
                cols={['批次', '状态', '成功 / 失败 / 总数', '操作']}
                rows={c.batches.map((b: Row) => [
                  date(b.created_at),
                  labels[b.status],
                  ['completed', 'failed', 'total'].map((k) => b.request_counts[k]).join(' / '),
                  <div className="flex">
                    {['validating', 'in_progress'].includes(b.status) ? (
                      <button onClick={() => act('batches/' + b.id + '/cancel', {})}>取消</button>
                    ) : (
                      <>
                        <button
                          onClick={() =>
                            run(
                              async () => {
                                const x = await api('batches/' + b.id + '/results', {})
                                download(
                                  b.id + '.jsonl',
                                  x.rows.map((i: Row) => JSON.stringify(i)).join('\n'),
                                )
                              },
                              '',
                              false,
                            )
                          }
                        >
                          下载结果
                        </button>
                        {b.request_counts.completed !== b.request_counts.total && (
                          <button
                            onClick={() => act('batches/' + b.id + '/retry?external=' + external, {})}
                          >
                            重试未完成项
                          </button>
                        )}
                      </>
                    )}
                  </div>,
                ])}
              />
            </Pane>
            <Pane title="数据集任务">{taskTable(jobs.filter((j) => j.task === 'batch'))}</Pane>
          </>
        )}
        {tab === '模型体验' && <Playground {...{ chats, props, external, consent }} />}
        {tab === '零代码精调' && (
          <>
            <section className="pane trainer">
              <div>
                <div className="trainrow">
                  <h3>训练方式</h3>
                  <div className="modes">
                    {(
                      [
                        ['pretrain', '使用无标注文本继续预训练', Database],
                        ['sft', '使用标注数据集定向优化模型', BrainCircuit],
                        ['grpo', '使用组内奖励优化回答偏好', Network],
                      ] as const
                    ).map(([id, text, I]) => (
                      <button
                        className={train.mode === id ? 'chosen' : ''}
                        key={id}
                        onClick={() => advance({ mode: id, validation: '' })}
                      >
                        <b>
                          <I />
                          {id === 'grpo' ? 'RL' : labels[id]}
                        </b>
                        <p>{text}</p>
                        <i>{train.mode === id && <Check />}</i>
                      </button>
                    ))}
                  </div>
                </div>
                <div className="trainrow">
                  <h3>模型配置</h3>
                  <div>
                    <div className="twos">
                      <label>
                        模型名称
                        <input
                          maxLength={60}
                          placeholder="2 至 60 个字符"
                          value={train.name}
                          onChange={(e) => advance({ name: e.target.value })}
                        />
                      </label>
                      <label>
                        基座模型
                        <select disabled>
                          <option>Qwen2.5-0.5B-Instruct</option>
                        </select>
                      </label>
                      <label>
                        训练方式
                        <input disabled value={labels[train.mode]} />
                      </label>
                      <label>
                        训练方法
                        <select
                          value={train.method}
                          onChange={(e) => advance({ method: e.target.value })}
                        >
                          <option value="merge">LoRA 合并精调</option>
                          <option value="lora">LoRA 适配器</option>
                          <option value="full">全量精调</option>
                        </select>
                      </label>
                    </div>
                    <label>
                      备注
                      <textarea
                        maxLength={300}
                        rows={3}
                        placeholder="请输入应用场景和预期效果"
                        value={train.note}
                        onChange={(e) => advance({ note: e.target.value })}
                      />
                    </label>
                    <small className="count">{train.note.length} / 300</small>
                  </div>
                </div>
                <div className="trainrow">
                  <h3>数据配置</h3>
                  <div>
                    <div className="bar">
                      <b>训练集</b>
                      <div className="flex">
                        {refresh}
                        <button onClick={() => go('数据集')}>
                          <Plus />
                          创建数据集
                        </button>
                      </div>
                    </div>
                    <p>
                      {train.mode === 'pretrain'
                        ? '仅使用输入列，忽略目标列。'
                        : '请使用已核验的虚构问答样本。'}{' '}
                      每次最多处理 250 条次。
                    </p>
                    {datasets(train.dataset, (v) => advance({ dataset: v }), '请选择训练集')}
                    {train.mode !== 'grpo' && (
                      <label>
                        验证集
                        {datasets(
                          train.validation,
                          (v) => advance({ validation: v }),
                          '可选，须与训练集独立',
                        )}
                      </label>
                    )}
                  </div>
                </div>
                <div className="trainrow">
                  <h3>参数配置</h3>
                  <div>
                    <div className="twos">
                      {numeric('lr', '学习率', 1e-10, 0.005, 1e-10)}
                      {numeric('epochs', '训练次数', 1, 50)}
                      {train.mode === 'grpo' && (
                        <>
                          <label>
                            奖励函数
                            <select
                              value={train.reward}
                              onChange={(e) => advance({ reward: e.target.value })}
                            >
                              <option value="similar">文本相似度</option>
                              <option value="contains">包含目标</option>
                              <option value="exact">严格匹配</option>
                              <option value="format">问题及建议格式与目标</option>
                            </select>
                          </label>
                          {numeric('groupSize', '每组回答数', 2, 8)}
                        </>
                      )}
                      {extra && (
                        <>
                          {train.method !== 'full' && (
                            <>
                              <label>
                                LoRA 秩
                                <select
                                  value={train.rank}
                                  onChange={(e) => advance({ rank: +e.target.value })}
                                >
                                  {[4, 8, 16].map((x) => (
                                    <option key={x}>{x}</option>
                                  ))}
                                </select>
                              </label>
                              {numeric('alpha', 'LoRA Alpha', 1, 128)}
                              {numeric('dropout', 'Dropout', 0, 0.9, 0.01)}
                              {numeric('saveEvery', '保存间隔（0 关闭）', 0, 250)}
                            </>
                          )}
                          {numeric('context', '上下文上限', 128, 2048)}
                          {numeric('batchSize', '有效批大小', 1, 16)}
                          {numeric('accumulation', '梯度累积', 1, 64)}
                          {numeric('warmup', '预热比例', 0, 1, 0.01)}
                        </>
                      )}
                    </div>
                    <button onClick={() => expand(!extra)}>
                      <ChevronDown />
                      {extra ? '收起参数' : '全部参数'}
                    </button>
                  </div>
                </div>
              </div>
              <div className="bill">
                <h3>训练资源</h3>
                <p>本机离线运行 · GPU 优先</p>
                <b>{data.sft ? '训练环境已配置' : '未就绪，请安装训练环境'}</b>
                <hr />
                <h4>本次训练预计处理</h4>
                <strong>{quantity} 条次</strong>
                <p>本机计算，无云端计费。合并或全量训练需额外的内存与磁盘空间。</p>
                {flag('确认数据已脱敏并同意占用本机计算资源', external, agree)}
                <button
                  disabled={
                    busy ||
                    !data.sft ||
                    !ops ||
                    !external ||
                    train.name.trim().length < 2 ||
                    !quantity ||
                    quantity > 250
                  }
                  className="primary"
                  onClick={() =>
                    act('jobs', { ...train, task: 'train', model: 'lora' }, '已进入训练队列')
                  }
                >
                  提交
                </button>
                <button onClick={() => go('模型训练')}>
                  知识路由训练 <ChevronRight />
                </button>
              </div>
            </section>
            <Pane title="训练任务" actions={refresh}>
              {taskTable(jobs.filter((j) => j.task === 'train'))}
            </Pane>
          </>
        )}
        {tab === '自有模型托管' && (
          <>
            <Pane
              title="本机资源"
              actions={
                admin && (
                  <>
                    <button onClick={() => connect({ ...newModel, protocol: 'weights' })}>
                      导入权重
                    </button>
                    {add}
                  </>
                )
              }
            >
              <p>
                {admin
                  ? '将可信的单文件权重、config.json 和分词器放入独立子目录，然后刷新。目录为 ' +
                    c.directory
                  : '请联系管理员导入服务。'}
              </p>
              <Grid
                cols={['模型', '接入方式', '地址 / 目录', '状态', '操作']}
                rows={custom.map((m) => [
                  m.name,
                  labels[m.protocol],
                  m.bundle || m.host,
                  m.enabled ? '运行中' : '已停止',
                  tools(m),
                ])}
              />
              {refresh}
            </Pane>
            <Pane title="操作日志">
              <Grid
                cols={['时间', '模型', '动作', '结果']}
                rows={c.logs.map((x: Row) => [date(x.updated), label(x.model), x.action, x.message])}
              />
            </Pane>
          </>
        )}
        {tab === '我的模型' && (
          <>
            <Pane title="版本与发布" actions={add}>
              <Grid
                cols={['模型', '版本', '来源', '已发布渠道', '操作']}
                rows={all.map((m) => [
                  m.name,
                  m.task ? m.id.slice(0, 8) : 'V' + (m.version || 1),
                  m.mode ? labels[m.mode] : source(m),
                  route(m.id)
                    .targets.map((x: string) => labels[x])
                    .join('、') || '—',
                  tools(m),
                ])}
              />
            </Pane>
            <Pane title="发布历史">
              <Grid
                cols={['时间', '模型', '操作人', '目标', '操作']}
                rows={c.releases.map((r: Row) => [
                  date(r.updated),
                  label(r.model),
                  r.author,
                  r.targets.map((x: string) => labels[x]).join('、') || '撤回',
                  admin && (
                    <button
                      onClick={() =>
                        popup('发布管理', {
                          model: r.model,
                          targets: r.targets,
                          evaluation: r.evaluation,
                          confirm: false,
                        })
                      }
                    >
                      恢复此发布
                    </button>
                  ),
                ])}
              />
            </Pane>
          </>
        )}
        {['数据集', '问答对抽取', '数据清洗与增强', 'Prompt 工程'].includes(tab) && (
          <DataLab {...{ chats, props, consent, external, run, busy }} />
        )}
        {tab === '模型评测' && ops && (
          <Pane title="多模型对比评测">
            <div className="flex">
              {chats.map((m) =>
                flag(m.name + ' · ' + m.id.slice(0, 6), selected.includes(m.id), () =>
                  select(multi(selected, m.id)),
                ),
              )}
            </div>
            <p>同一独立数据集，每个模型生成一份报告。在详情中可进行逐条人工复核。</p>
            {datasets(ds, setDs)}
            <div className="bar">
              {externalModel ? consent : <span />}
              <button
                className="primary"
                disabled={!selected.length || !ds || busy || (externalModel && !external)}
                onClick={() =>
                  run(async () => {
                    for (const model of selected)
                      await api('jobs', {
                        name: '对比 · ' + label(model).slice(0, 30),
                        task: 'eval',
                        model,
                        dataset: ds,
                        external,
                      })
                  }, '已提交对比评测')
                }
              >
                开始对比
              </button>
            </div>
          </Pane>
        )}

        <dialog ref={dialog} onCancel={() => show('')}>
          <div className="bar">
            <h2>{modal}</h2>
            <button aria-label="关闭窗口" onClick={() => show('')}>
              <X />
            </button>
          </div>
          {['自主接入模型', '编辑模型'].includes(modal) && (
            <>
              <label>
                服务类型
                <select
                  value={f.protocol}
                  onChange={(e) => patch({ protocol: e.target.value, bundle: '', vision: false })}
                >
                  {['chat', 'responses', 'messages', 'embedding', 'rerank', 'weights'].map((p) => (
                    <option key={p} value={p}>
                      {labels[p]}
                    </option>
                  ))}
                </select>
              </label>
              {fields('name', '模型名称 / 上游 model ID')}
              {f.protocol === 'weights' ? (
                <label>
                  本机权重目录
                  <select value={f.bundle} onChange={(e) => patch({ bundle: e.target.value })}>
                    <option value="">选择目录</option>
                    {c.folders.map((n: string) => (
                      <option key={n}>{n}</option>
                    ))}
                  </select>
                  <small>{c.directory}</small>
                </label>
              ) : (
                <>
                  {f.protocol === 'chat' && (
                    <div className="flex">
                      {[
                        ['Ollama', 11434],
                        ['vLLM', 8080],
                        ['LM Studio', 1234],
                      ].map(([n, port]) => (
                        <button
                          key={n}
                          onClick={() => patch({ endpoint: 'http://127.0.0.1:' + port + '/v1' })}
                        >
                          {n}
                        </button>
                      ))}
                    </div>
                  )}
                  {fields('endpoint', '服务地址（含版本前缀，例如 https://example.org/v1）')}
                  {fields(
                    'token',
                    f.id ? '上游凭证（留空保留，变更地址请重新输入）' : '上游凭证（本地可留空）',
                    'password',
                  )}
                  {isText(f) && flag('支持视觉输入', f.vision, (v) => patch({ vision: v }))}
                </>
              )}
              <p>保存后需测试并启用。编辑已发布模型会撤销原有发布。</p>
              <button
                className="primary"
                disabled={busy || !f.name || !(f.protocol === 'weights' ? f.bundle : f.endpoint)}
                onClick={() => act('providers', f, '已保存，请测试并启用')}
              >
                保存模型
              </button>
            </>
          )}
          {modal === '创建 API Key' && (
            <>
              {fields('name', '密钥名称')}
              <h4>授权模型</h4>
              {usable
                .filter((m) => route(m.id).targets.includes('api'))
                .map((m) =>
                  flag(m.name + ' · ' + m.id.slice(0, 6), f.models.includes(m.id), () =>
                    patch({ models: multi(f.models, m.id) }),
                  ),
                )}
              {!usable.some((m) => route(m.id).targets.includes('api')) && (
                <button onClick={() => go('实时推理')}>请先在发布管理中启用开放 API</button>
              )}
              <div className="twos">
                {[
                  ['days', '有效天数'],
                  ['rpm', '每分钟请求数'],
                  ['tpm', '每分钟 Token'],
                  ['parallel', '并发数'],
                  ['quota', '月 Token 限额（0 不限）'],
                ].map(([k, t]) => fields(k, t, 'number', k === 'quota' ? 0 : 1))}
              </div>
              <button
                className="primary"
                disabled={!f.name || !f.models.length || busy}
                onClick={() => issue(f)}
              >
                确认创建
              </button>
            </>
          )}
          {modal === '保存 API Key' && (
            <>
              <p>请立即保管以下密钥，关闭后无法再次查看。</p>
              <code>{f.value}</code>
              <button onClick={() => copy(f.value)}>
                <Copy />
                复制密钥
              </button>
            </>
          )}
          {modal === '发布管理' && (
            <>
              <h3>{label(f.model)}</h3>
              <p>选择保留的发布范围。取消全部勾选将撤回服务。导诊只允许同时发布一个模型，发布后由平台管理。撤回后仅保留本地导诊规则。</p>
              {data.models.some((m: Row) => m.id === f.model) &&
                !c.routes.some((r: Row) => r.model === f.model) && (
                  <p>
                    此模型沿用原有问诊配置。首次保存即按下方勾选范围发布，取消智能问诊会将其移出患者端。
                  </p>
                )}
              {['api', 'consult', 'triage'].map((k) =>
                flag(
                  labels[k],
                  f.targets.includes(k),
                  () => patch({ targets: multi(f.targets, k) }),
                  k !== 'api' && !isText(find(f.model) || {}),
                ),
              )}
              {f.targets.some((v: string) => v !== 'api') && (
                <>
                  <label>
                    关联同版本独立评测
                    <select value={f.evaluation} onChange={(e) => patch({ evaluation: e.target.value })}>
                      <option value="">选择报告</option>
                      {jobs
                        .filter((r) => r.task === 'eval' && r.model === f.model && r.status === 'done')
                        .map((j) => (
                          <option key={j.id} value={j.id}>
                            {j.name} · {j.count} 条 · {Math.round(j.accuracy * 100)}% · 风险 {j.risk}
                          </option>
                        ))}
                    </select>
                  </label>
                  <button onClick={() => go('模型评测')}>
                    前往评测 <ChevronRight />
                  </button>
                  {flag('已确认评测和数据流向，仅限虚构病例测试', f.confirm, (v) =>
                    patch({ confirm: v }),
                  )}
                </>
              )}
              <button
                disabled={busy}
                className="primary"
                onClick={() => act('routes', f, '发布范围已更新')}
              >
                确认更新
              </button>
            </>
          )}
          {modal === '接口文档' && (
            <>
              <p>
                将平台 API Key 放入 Authorization Bearer 请求头。Messages 也支持 x-api-key。使用平台
                modelId，流式调用设置 stream 为 true。
              </p>
              <code>{f.model}</code>
              {paths[category(find(f.model) || {})].map(([name, url]: string[]) => {
                const example =
                  'curl ' +
                  location.origin +
                  url +
                  ' -H "Authorization: Bearer $ZW_API_KEY" -H "Content-Type: application/json" -d ' +
                  String.fromCharCode(39) +
                  JSON.stringify({
                    model: f.model,
                    ...(url.includes('responses') || url.includes('embeddings')
                      ? { input: '你好' }
                      : url.includes('rerank')
                        ? { query: '健康', documents: ['健康教育'] }
                        : { messages: [{ role: 'user', content: '你好' }], max_tokens: 128 }),
                  }) +
                  String.fromCharCode(39)
                return (
                  <div key={name}>
                    <div className="bar">
                      <b>{name}</b>
                      <button onClick={() => copy(example)}>复制 cURL</button>
                    </div>
                    <pre>{example}</pre>
                  </div>
                )
              })}
              <small>支持单候选文本和内联图片。视频先抽帧。工具调用和有状态响应暂不支持。</small>
            </>
          )}
          {modal && error && <div className="warning">{error}</div>}
          {busy && <p>正在处理…</p>}
        </dialog>
      </div>
    </ConfigProvider>
  )
}

async function frames(file: File) {
  if (file.size > 32 * 1024 * 1024) throw Error('媒体不得超过 32 MB')
  const video = file.type.startsWith('video'),
    media = video ? document.createElement('video') : new Image(),
    url = URL.createObjectURL(file)
  try {
    await new Promise<void>((resolve, reject) => {
      media.addEventListener(video ? 'loadeddata' : 'load', () => resolve(), { once: true })
      media.onerror = () => reject(Error('浏览器无法解码媒体'))
      media.src = url
    })
    const w = media instanceof HTMLVideoElement ? media.videoWidth : media.naturalWidth,
      h = media instanceof HTMLVideoElement ? media.videoHeight : media.naturalHeight
    const canvas = document.createElement('canvas'),
      scale = Math.min(1, 768 / Math.max(w, h))
    canvas.width = w * scale
    canvas.height = h * scale
    const images = []
    for (const t of video ? [0.1, 0.5, 0.9] : [0]) {
      if (media instanceof HTMLVideoElement)
        await new Promise<void>((resolve, reject) => {
          media.onseeked = () => resolve()
          media.onerror = () => reject(Error('抽帧失败'))
          media.currentTime = media.duration * t
        })
      canvas.getContext('2d')!.drawImage(media, 0, 0, canvas.width, canvas.height)
      images.push(canvas.toDataURL('image/jpeg', 0.78))
    }
    return images
  } finally {
    URL.revokeObjectURL(url)
  }
}
function Playground({
  props,
  chats,
  consent,
  external,
}: {
  props: Props
  chats: Row[]
  consent: ReactNode
  external: boolean
}) {
  const { picked, data, note } = props
  const [ids, set] = useState<string[]>([
      chats.find((m) => m.id === picked)?.id || chats[0]?.id || '',
      '',
    ]),
    [text, edit] = useState(''),
    [images, attach] = useState<string[]>([]),
    [history, update] = useState<Row>({}),
    [params, tune] = useState<Row>({ temperature: 0.7, top_p: 1, max_tokens: 512 }),
    [pending, wait] = useState(false),
    [system, prompt] = useState('')
  const cancel = useRef<AbortController | null>(null)
  useEffect(() => () => cancel.current?.abort(), [])
  const send = async () => {
    const controller = new AbortController()
    cancel.current = controller
    wait(true)
    const content = images.length
      ? [{ type: 'text', text }, ...images.map((url) => ({ type: 'image_url', image_url: { url } }))]
      : text
    edit('')
    attach([])
    try {
      await Promise.all(
        ids.filter(Boolean).map(async (id) => {
          const previous = history[id] || [],
            msgs = [...previous.filter((x: Row) => !x.error).slice(-10), { role: 'user', content }]
          const show = (value: string, error = false) =>
            update((h) => ({
              ...h,
              [id]: [
                ...previous,
                { role: 'user', content },
                { role: 'assistant', content: value, error },
              ],
            }))
          let answer = ''
          show('')
          try {
            const res = await fetch('/api/maas/play', {
              method: 'POST',
              headers: { 'X-Zhiwen': '1', 'Content-Type': 'application/json' },
              signal: controller.signal,
              body: JSON.stringify({
                ...params,
                model: id,
                external,
                stream: true,
                messages: system ? [{ role: 'system', content: system }, ...msgs] : msgs,
              }),
            })
            if (!res.ok) {
              if (res.status === 401) window.dispatchEvent(new Event('expired'))
              throw Error((await res.json()).detail)
            }
            const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader()
            let buffer = ''
            while (true) {
              const chunk = await reader.read()
              if (chunk.done) throw Error('响应提前中断')
              buffer += chunk.value
              const lines = buffer.split('\n')
              buffer = lines.pop() || ''
              for (const line of lines) {
                if (!line.startsWith('data:')) continue
                const part = line.slice(5).trim()
                if (part === '[DONE]') return
                const packet = JSON.parse(part)
                if (packet.error) throw Error(packet.error.message)
                answer += packet.choices?.[0]?.delta?.content || ''
                show(answer)
              }
            }
          } catch (e: any) {
            show(controller.signal.aborted ? '已停止' : e.message || '请求失败', true)
          }
        }),
      )
    } finally {
      wait(false)
    }
  }
  return (
    <Pane
      title="推理参数"
      actions={
        <button onClick={() => update({})} disabled={pending}>
          清空会话
        </button>
      }
    >
      <div className="twos">
        {ids.map((id, i) => (
          <label key={i}>
            {i ? '对比模型（可选）' : '主模型'}
            <select
              disabled={pending}
              value={id}
              onChange={(e) => set(ids.map((x, j) => (j === i ? e.target.value : x)))}
            >
              <option value="">选择模型</option>
              {chats.map((m) => (
                <option key={m.id} disabled={ids[1 - i] === m.id} value={m.id}>
                  {m.name} · {m.id.slice(0, 6)}
                </option>
              ))}
            </select>
          </label>
        ))}
      </div>
      <details>
        <summary>系统提示与采样参数</summary>
        <select onChange={(e) => prompt(e.target.value)}>
          <option value="">选择已发布 Prompt</option>
          {data.console.prompts
            .filter((p: Row) => p.published)
            .map((p: Row) => (
              <option key={p.id} value={p.content}>
                {p.name}
              </option>
            ))}
        </select>
        <textarea placeholder="系统提示" value={system} onChange={(e) => prompt(e.target.value)} />
        <div className="twos">
          {Object.entries(params).map(([k, v]) => (
            <label key={k}>
              {k}
              <input
                type="number"
                value={v}
                step={k === 'max_tokens' ? 1 : 0.1}
                onChange={(e) => tune({ ...params, [k]: +e.target.value })}
              />
            </label>
          ))}
        </div>
      </details>
      <div className="twos">
        {ids.filter(Boolean).map((id) => (
          <div className="conversation" key={id}>
            <b>{chats.find((m) => m.id === id)?.name}</b>
            {(history[id] || []).map((r: Row, i: number) => (
              <div key={i} className={r.role}>
                <small>{r.role === 'user' ? '用户' : '模型'}</small>
                {typeof r.content === 'string'
                  ? r.content || '等待首字…'
                  : r.content.map(
                      (x: Row, j: number) => x.text || <img key={j} src={x.image_url.url} />,
                    )}
              </div>
            ))}
          </div>
        ))}
      </div>
      <textarea
        value={text}
        onChange={(e) => edit(e.target.value)}
        placeholder="输入测试内容，Ctrl + Enter 发送"
        onKeyDown={(e) => {
          if (e.ctrlKey && e.key === 'Enter' && text.trim() && ids[0] && !pending) void send()
        }}
      />
      <div className="flex">
        {images.map((url) => (
          <button key={url.slice(-60)} onClick={() => attach(images.filter((x) => x !== url))}>
            <img src={url} />
            <X />
          </button>
        ))}
      </div>
      <div className="bar">
        <label>
          图片或视频（取 3 帧）
          <input
            type="file"
            accept="image/*,video/*"
            disabled={
              pending || !ids.filter(Boolean).every((id) => chats.find((m) => m.id === id)?.vision)
            }
            onChange={(e) => {
              const file = e.target.files?.[0]
              if (file)
                frames(file)
                  .then(attach)
                  .catch((e) => note(e.message))
            }}
          />
        </label>
        {consent}
        {pending ? (
          <button onClick={() => cancel.current?.abort()}>停止生成</button>
        ) : (
          <button className="primary" disabled={!ids[0] || !text.trim()} onClick={send}>
            <Send />
            发送
          </button>
        )}
      </div>
    </Pane>
  )
}

type Lab = {
  props: Props
  chats: Row[]
  consent: ReactNode
  external: boolean
  busy: boolean
  run: (f: () => Promise<unknown>, message?: string, refresh?: boolean) => void
}
function DataLab({ props, chats, consent, external, run, busy }: Lab) {
  const { tab, data, api, go } = props
  const [text, set] = useState(''),
    [pairs, edit] = useState(''),
    [name, title] = useState(''),
    [model, pick] = useState(chats[0]?.id || ''),
    [ok, check] = useState(false),
    [augment, add] = useState(false),
    [vars, bind] = useState<Row>({}),
    [answer, show] = useState(''),
    [report, stats] = useState('')
  const prompt = tab === 'Prompt 工程',
    extract = tab === '问答对抽取',
    clean = tab === '数据清洗与增强',
    sets = data.datasets.filter((r: Row) => !r.archived)
  const keys = [...new Set(Array.from(text.matchAll(/\{\{([\w\u4e00-\u9fff]+)\}\}/g), (m) => m[1]))]
  const rendered = text.replace(/\{\{([\w\u4e00-\u9fff]+)\}\}/g, (_, k) => vars[k] || '')
  const serialize = (rows: string[][]) =>
    rows.map((r) => r.map((v) => v.replace(/[\t\r\n]+/g, ' ').trim()).join('\t')).join('\n')
  const parse = () =>
    pairs
      .split('\n')
      .filter((v) => v.trim())
      .map((v) => v.split('\t').map((i) => i.trim()))
  const prepare = () => {
    const rows = parse(),
      seen = new Map<string, string>()
    for (const [q, a] of rows) {
      if (!q || !a) continue
      if (seen.has(q) && seen.get(q) !== a) throw Error('目标存在冲突，请核对 ' + q.slice(0, 40))
      seen.set(q, a)
    }
    edit(serialize([...seen]))
    stats(
      '处理 ' +
        rows.length +
        ' 条，保留 ' +
        seen.size +
        ' 条，移除空项和重复项 ' +
        (rows.length - seen.size) +
        ' 条',
    )
  }
  const test = () =>
    run(
      async () => {
        if (extract && text.length > 12000) throw Error('请选择不超过 12000 字的文档片段')
        const content = prompt
          ? rendered
          : '仅根据资料生成最多十对问答。只返回 JSON 数组，每个元素为两个字符串组成的数组，依次为问题和答案。资料如下\n' +
            text
        const v = await api('play', {
          model,
          external,
          messages: [{ role: 'user', content }],
          max_tokens: 2048,
        })
        const s = v.choices[0].message.content
        if (prompt) show(s)
        else {
          try {
            const r = JSON.parse(s.slice(s.indexOf('['), s.lastIndexOf(']') + 1))
            if (!r.length || !r.every((p: any) => Array.isArray(p) && p.length === 2)) throw Error()
            edit(serialize(r))
            check(false)
          } catch {
            throw Error('未获得有效问答数组，请切换模型或使用本地抽取。')
          }
        }
      },
      '',
      false,
    )
  const upload = (
    <label>
      导入 {extract ? 'TXT、PDF、DOCX' : 'CSV、TSV、XLSX、JSON、JSONL 或 TXT'}
      <input
        type="file"
        accept={extract ? '.txt,.pdf,.docx' : '.csv,.tsv,.xlsx,.json,.jsonl,.txt'}
        onChange={(e) => {
          const file = e.target.files?.[0]
          if (!file) return
          run(
            async () => {
              const d = await api('import?name=' + encodeURIComponent(file.name), file)
              title(file.name.split('.')[0].slice(0, 50))
              check(false)
              if (extract) set(d.text)
              else
                edit(
                  serialize(
                    d.rows ||
                      d.text
                        .split(/\n/)
                        .filter(Boolean)
                        .map((q: string) => [q, '预训练']),
                  ),
                )
            },
            '文件已解析，请复核',
            false,
          )
          e.target.value = ''
        }}
      />
    </label>
  )
  const tester = (
    <>
      <div className="flex">
        <select aria-label="选择测试模型" value={model} onChange={(e) => pick(e.target.value)}>
          {chats.map((m) => (
            <option key={m.id} value={m.id}>
              {m.name}
            </option>
          ))}
        </select>
        {consent}
        <button className="outline" disabled={busy || !model || !text} onClick={test}>
          <Play />
          {prompt ? '测试模板' : '模型抽取'}
        </button>
      </div>
      {answer && <pre>{answer}</pre>}
    </>
  )
  const saveTemplate = (published: boolean) =>
    run(
      async () => {
        await api('prompts', { name, content: text, published })
      },
      published ? '已发布，可在模型体验中选取' : '草稿已保存',
    )
  if (prompt)
    return (
      <>
        <Pane title="模板编辑器">
          <label>
            名称
            <input value={name} onChange={(e) => title(e.target.value)} />
          </label>
          <label>
            提示词
            <textarea
              value={text}
              onChange={(e) => set(e.target.value)}
              placeholder="请用通俗语言解释 {{主题}}，列出 {{数量}} 条要点。"
            />
          </label>
          <div className="twos">
            {keys.map((k) => (
              <label key={k}>
                {k}
                <input value={vars[k] || ''} onChange={(e) => bind({ ...vars, [k]: e.target.value })} />
              </label>
            ))}
          </div>
          <pre>{rendered || '填写模板后显示预览'}</pre>
          {tester}
          <div className="flex">
            <button onClick={() => saveTemplate(false)}>保存草稿</button>
            <button
              className="primary"
              disabled={!text || !name || busy}
              onClick={() => saveTemplate(true)}
            >
              发布新版本
            </button>
          </div>
        </Pane>
        <Pane title="版本历史">
          <Grid
            cols={['名称', '版本', '状态', '创建人', '操作']}
            rows={data.console.prompts.map((r: Row) => [
              r.name,
              'V' + r.version,
              r.published ? '已发布' : '未发布',
              r.author,
              <button
                onClick={() => {
                  title(r.name)
                  set(r.content)
                  bind({})
                  show('')
                }}
              >
                加载此版本
              </button>,
            ])}
          />
        </Pane>
      </>
    )
  const panel = (
    <>
      {upload}
      {extract ? (
        <>
          <select
            aria-label="选择知识条目"
            onChange={(e) => {
              const m = data.documents.find((d: Row) => d.id === e.target.value)?.live
              if (m) {
                title(m.title)
                set(m.steps.map((r: string[]) => r.join('：')).join('\n'))
                edit('')
                check(false)
              }
            }}
          >
            <option value="">或从已发布知识中选择</option>
            {data.documents
              .filter((d: Row) => d.live)
              .map((m: Row) => (
                <option key={m.id} value={m.id}>
                  {m.live.title}
                </option>
              ))}
          </select>
          <textarea
            rows={6}
            placeholder="粘贴原文，支持 问：… 答：… 或 标题：内容"
            value={text}
            onChange={(e) => set(e.target.value)}
          />
          <button
            onClick={() =>
              run(
                async () => {
                  const rows = [...text.matchAll(/(?:问|Q)[:：](.+?)\s*(?:答|A)[:：]([^\n]+)/g)].map(
                    (m) => [m[1], m[2]],
                  )
                  if (!rows.length)
                    for (const line of text.split('\n')) {
                      const match = line.match(/^(.{1,100}?)[：:](.+)$/)
                      if (match) rows.push([match[1], match[2]])
                    }
                  if (!rows.length) throw Error('未识别到问答段落，可使用模型抽取')
                  edit(serialize(rows))
                  check(false)
                },
                '',
                false,
              )
            }
          >
            本地格式抽取
          </button>
          {tester}
        </>
      ) : (
        <select
          aria-label="加载样本"
          onChange={(e) => {
            const id = e.target.value
            if (id)
              run(
                async () => {
                  const s = await api('datasets/' + id)
                  title(s.name)
                  edit(serialize(s.rows))
                  check(false)
                },
                '',
                false,
              )
          }}
        >
          <option value="">或加载已有数据集</option>
          {sets.map((r: Row) => (
            <option key={r.id} value={r.id}>
              {r.name} · v{r.version}
            </option>
          ))}
        </select>
      )}
      <label>
        数据集名称
        <input value={name} onChange={(e) => title(e.target.value)} />
      </label>
      <label>
        样本预览与校对 · {parse().length} 条
        <textarea
          rows={7}
          value={pairs}
          onChange={(e) => {
            edit(e.target.value)
            check(false)
          }}
          placeholder="每行输入和目标以制表符分隔，TXT 按继续预训练文本处理"
        />
      </label>
      <div className="flex">
        <button onClick={() => run(async () => prepare(), '', false)}>清洗预览</button>
        <button
          onClick={() =>
            download(
              'dataset.jsonl',
              parse()
                .map(([input, output]) => JSON.stringify({ input, output }))
                .join('\n'),
            )
          }
        >
          导出 JSONL
        </button>
        {flag('增加“请问”句式变体', augment, add)}
      </div>
      <p>{report}</p>
      {flag('已逐项核对，确认只含虚构且安全的样本', ok, check)}
      <button
        className="primary"
        disabled={!ok || busy || !pairs || name.length < 2}
        onClick={() =>
          run(async () => {
            await api('datasets', { name, rows: parse(), synthetic: true, augment })
            check(false)
            if (tab !== '数据集') go('数据集')
          }, '已生成数据集版本')
        }
      >
        确认入库
      </button>
    </>
  )
  return (
    <Pane>
      {clean || extract ? (
        panel
      ) : (
        <details>
          <summary>导入文件与版本编辑</summary>
          {panel}
        </details>
      )}
    </Pane>
  )
}
