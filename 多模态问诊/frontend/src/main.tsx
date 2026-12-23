import { useState, useEffect, useRef } from 'react'
import { createRoot } from 'react-dom/client'
import {
  Activity,
  ArrowUp,
  ArrowUpRight,
  AudioLines,
  Bot,
  ChevronDown,
  ClipboardList,
  FileText,
  History,
  Globe,
  ImagePlus,
  Images,
  LoaderCircle,
  MessageSquarePlus,
  Plus,
  ShieldCheck,
  Square,
  Stethoscope,
  TriangleAlert,
  X,
} from 'lucide-react'
import { Settings, Learning, Preview, Picker, type Visual } from './Multimedia'
import Guide from './Guide'
import Welcome from './Welcome'
import { Dialog, Media, HistoryList, Summary } from './Panels'
import { type Chat, type Info, type Kind, streamTurn, sourceName, request, errorText, when } from './api'
import './styles.css'

const captions = {
  visual: '图片与视频',
  voice: '语音输入',
  report: '上传报告',
  consent: '问诊与隐私设置',
  history: '问诊记录',
  summary: '问诊小结',
}
type Panel = keyof typeof captions
const engines = {
  local: '本地引导',
  fallback: '模型回答未采用 · 已切换本地引导',
  safety: '急危提示',
  glm: '',
}
const initial = '请描述你的症状或健康问题，也可以添加语音、报告、图片或视频…'

type InFlight = { text: string; sources: Kind[]; time: number; answer: string }

function App() {
  const [info, config] = useState<Info>()
  const [chat, setChat] = useState<Chat>()
  const [panel, show] = useState<Panel>()
  const [mode, setMode] = useState<string>()
  const model = info?.models.find((m) => m.id === mode)
  const [web, setWeb] = useState(false)
  const [visual, attach] = useState<Visual>()
  const [clips, setClips] = useState<Record<string, Visual>>({})
  const [pending, setPending] = useState(false)
  const [draft, write] = useState('')
  const [manual, setManual] = useState(false)
  const [hint, placeholder] = useState(initial)
  const [modes, setSources] = useState<Kind[]>([])
  const [busy, progress] = useState('')
  const [error, fail] = useState('')
  const [seed, reset] = useState(1)
  const input = useRef<HTMLTextAreaElement>(null)
  const end = useRef<HTMLDivElement>(null)
  const retry = useRef<{ id: string; key: string; fingerprint: string } | undefined>(undefined)
  const last = chat?.turns.at(-1)
  const [sending, setSending] = useState<InFlight>()
  const active = useRef<AbortController | null>(null)
  const [dismissed, setDismissed] = useState<string[]>([])
  const stick = useRef(true)
  const offer = chat && !chat.urgent && !sending && (manual || last?.guide || chat.link ||
    (chat.triage_offer && !dismissed.includes(chat.id)))
  useEffect(() => () => active.current?.abort(), [])

  useEffect(() => {
    request<Info>('/bootstrap')
      .then(async (boot) => {
        config(boot)
        const resume = new URLSearchParams(location.hash.slice(1)).get('resume') || history.state?.resume
        if (!resume) return
        history.replaceState(null, '', location.pathname)
        if (!boot.history.some(h => h.id === resume)) {
          fail('原问诊已过期或此浏览器没有权限，请查看问诊记录。')
          return
        }
        progress('正在恢复问诊…')
        try {
          setChat(await request<Chat>('/chats/' + resume))
        } finally {
          progress('')
        }
      })
      .catch((e) => fail(errorText(e)))
  }, [])
  useEffect(() => {
    if (!stick.current || !end.current) return
    const area = end.current.parentElement!
    const card = area.querySelector<HTMLElement>('.route-card')
    if (card && card.offsetHeight > area.clientHeight - 18) {
      card.scrollIntoView({ block: 'start' })
      return
    }
    const latest = area.querySelector<HTMLElement>('article:last-of-type .reply')
    if (card && area.scrollHeight - area.clientHeight < 70) {
      area.scrollTop = 0
      return
    }
    if (!card && !sending && latest && latest.offsetHeight + 16 > area.clientHeight) {
      latest.scrollIntoView({ block: 'start' })
    } else {
      end.current.scrollIntoView({ block: 'end' })
    }
  }, [chat, busy, sending, offer, manual])
  function close() {
    if (!busy) {
      show(undefined)
      setPending(false)
      fail('')
    }
  }
  function update(c: Chat) {
    setChat(c)
    const { id, title, updated, urgent, version } = c
    config(
      (old) =>
        old && {
          ...old,
          history: [
            { id, title, updated, urgent, version },
            ...old.history.filter((h) => h.id !== id),
          ].slice(0, 100),
        },
    )
  }
  function clear() {
    setManual(false)
    attach(undefined)
    write('')
    setSources([])
    placeholder(initial)
    retry.current = undefined
  }
  function fresh() {
    if (busy) return
    clear()
    stick.current = true
    setClips({})
    setChat(undefined)
    close()
    reset((s) => s + 1)
  }
  function choose(text: string, h?: string) {
    if (h) placeholder(h)
    if (text) write((prev) => (prev ? prev + '\n' + text : text))
    input.current?.focus()
  }
  function startTransfer() {
    if (!chat || chat.urgent) return
    close()
    stick.current = true
    setManual(true)
    requestAnimationFrame(() => (end.current?.parentElement?.querySelector('.route-card') || end.current)?.scrollIntoView({block: 'nearest'}))
  }
  async function perform(label: string, fn: () => Promise<void>) {
    if (busy) return
    fail('')
    progress(label)
    try {
      await fn()
    } catch (e) {
      fail(errorText(e))
    } finally {
      progress('')
    }
  }
  const send = (choice = mode, search = web, confirmed = false) => {
    const text =
      draft.trim() ||
      (visual ? (visual.kind === 'image' ? '请描述这张图片的内容。' : '请描述这段视频的关键画面。') : '')
    if (!text || busy || !info) return
    if (text.length > 3000) {
      fail('请将这次输入精简到 3000 字以内。')
      return
    }
    if (
      !choice ||
      (visual && !confirmed) ||
      (choice !== 'local' && !info.models.some((m) => m.id === choice))
    ) {
      show('consent')
      setPending(true)
      return
    }
    show(undefined)
    setPending(false)
    if (active.current) return
    const controller = new AbortController()
    active.current = controller
    const sources: Kind[] = visual ? [...modes, visual.kind] : modes.length ? modes : ['text']
    const fingerprint = JSON.stringify([
      text,
      modes,
      choice,
      search,
      visual?.id,
      chat?.id,
      chat?.version,
    ])
    if (retry.current?.fingerprint !== fingerprint) {
      retry.current = { id: chat?.id || crypto.randomUUID(), key: crypto.randomUUID(), fingerprint }
    }
    const { id, key } = retry.current
    stick.current = true
    setSending({ text, sources, time: Math.floor(Date.now() / 1000), answer: '' })
    write('')
    setSources([])
    void perform('正在发送…', async () => {
      let timedOut = false
      const timeout = window.setTimeout(() => {
        timedOut = true
        controller.abort()
      }, 90000)
      try {
        const c = await streamTurn(
          id,
          {
            text,
            consent: true,
            cloud: choice !== 'local',
            model_id: choice === 'local' ? undefined : choice,
            web: search,
            frames: visual?.frames,
            sources,
            version: chat?.version || 0,
            request_id: key,
          },
          controller.signal,
          (name, value) => {
            if (name === 'status') progress(value)
            else setSending((current) => current && { ...current, answer: current.answer + value })
          },
        )
        if (c.triage_offer === 'department' || c.triage_offer === 'visit')
          setDismissed((ids) => ids.filter((item) => item !== id))
        if (visual)
          setClips((prev) => Object.fromEntries([...Object.entries(prev).slice(-2), [key, visual]]))
        update(c)
        clear()
      } catch (e) {
        write(draft)
        setSources(modes)
        if (controller.signal.aborted)
          throw new Error(
            timedOut
              ? '等待超时，草稿已恢复，可重新发送。'
              : '已停止接收，草稿已恢复。请先核对问诊记录。',
          )
        throw e
      } finally {
        window.clearTimeout(timeout)
        active.current = null
        setSending(undefined)
      }
    })
  }
  function accept(choice: string, search: boolean) {
    setWeb(search)
    setMode(choice)
    close()
    if (pending) send(choice, search, true)
  }
  function openSaved(id: string, link: string) {
    if (draft.trim() || visual) {
      fail('输入框里还有未发送的内容，请先发送或清空，再打开完整导诊。')
      return
    }
    history.replaceState({resume: id}, '', location.pathname)
    location.assign(link + '&from=' + id)
  }
  function guide(path: string, data: Record<string, string>) {
    if (!chat || busy) return
    const opening = path === 'triage'
    if (opening && (draft.trim() || visual)) {
      fail('输入框里还有未发送的内容，请先发送或清空，再打开完整导诊。')
      return
    }
    stick.current = true
    void perform(opening ? '正在打开完整导诊…' : '正在匹配科室…', async () => {
      const next = opening && chat.link ? chat : await request<Chat>('/chats/' + chat.id + '/' + path, {
        ...data, version: chat.version, share_consent: true,
      })
      update(next)
      if (opening && next.link) {
        openSaved(next.id, next.link)
      }
    })
  }
  const openChat = (id: string) =>
    void perform('正在加载…', async () => {
      const result = await request<Chat>('/chats/' + id)
      clear()
      stick.current = true
      setClips({})
      setChat(result)
      show(undefined)
    })
  const remove = (id: string) =>
    void perform('正在删除…', async () => {
      await request('/chats/' + id, undefined, 'DELETE')
      config((prev) => prev && { ...prev, history: prev.history.filter((h) => h.id !== id) })
      if (id === chat?.id) {
        clear()
        setClips({})
        setChat(undefined)
      }
    })
  const err = error && (
    <div role="alert" className="err">
      {error}
      <button aria-label="关闭提示" onClick={() => fail('')}>
        <X size={16} />
      </button>
    </div>
  )
  return (
    <div className="shell">
      <header>
        <div className="top">
          <button className="brand" onClick={fresh} disabled={!!busy}>
            <img src="/mark.svg" alt="" />
            知问健康
          </button>
          <nav>
            <button className="active" disabled={!!busy} onClick={fresh}>
              <Stethoscope />
              智能问诊
            </button>
            <button disabled={!!busy} onClick={() => show('history')}>
              <History />
              问诊记录
            </button>
          </nav>
          <button
            className="privacy"
            disabled={!!busy}
            aria-label="隐私设置"
            onClick={() => show('consent')}
          >
            <ShieldCheck size={18} />
            <span>隐私设置</span>
          </button>
        </div>
      </header>
      <main>
        {!chat && !busy && <Welcome key={seed} onPick={choose} onReport={() => show('report')} />}
        {(chat || busy) && (
          <section className="conversation">
            <div className="bar">
              <b>
                <Activity size={18} />
                多模态问诊
              </b>
              <div>
                {chat && (
                  <button disabled={!!busy} onClick={() => show('summary')}>
                    <ClipboardList />
                    问诊小结
                  </button>
                )}
                <button disabled={!!busy} onClick={fresh}>
                  <MessageSquarePlus />
                  新问诊
                </button>
              </div>
            </div>
            <div
              className="scroll"
              role="log"
              aria-live="polite"
              onScroll={(e) => {
                const area = e.currentTarget
                stick.current = area.scrollHeight - area.scrollTop - area.clientHeight < 85
              }}
            >
              {chat?.turns.map((t, i) => (
                <article key={t.request_id}>
                  <div className="mine">
                    <small>
                      {t.sources.map((s) => sourceName[s]).join(' + ')} · {when(t.time)}
                    </small>
                    {clips[t.request_id] ? (
                      <Preview visual={clips[t.request_id]} />
                    ) : t.sources.some((s) => s === 'image' || s === 'video') ? (
                      <small>画面未留存</small>
                    ) : null}
                    <div>{t.text}</div>
                  </div>
                  <div className={'reply' + (t.urgent ? ' urgent' : '')}>
                    <img src="/xiaozhi.png" alt="" />
                    <div>
                      <small>小知{engines[t.engine] ? ' · ' + engines[t.engine] : ''}</small>
                      <div className="bubble">
                        {t.urgent && (
                          <h3>
                            <TriangleAlert />
                            请优先寻求线下紧急帮助
                          </h3>
                        )}
                        {t.answer}
                        {t.question && <strong>{t.question}</strong>}
                        {t.urgent && (
                          <a className="call" href="tel:120">
                            拨打 120
                          </a>
                        )}
                      </div>
                      {t.resource && !t.urgent && <Learning item={t.resource} />}
                      {i < chat.turns.length - 1 && !chat.urgent && (t.guide?.department || t.saved_link) && (
                        <div className="route-actions guide-history">
                          {t.guide?.department && <span>当时的选科建议 · {t.guide.department}</span>}
                          {t.saved_link && <button disabled={!!busy} onClick={() => openSaved(chat.id, t.saved_link!)}>
                            查看这次导诊<ArrowUpRight size={14} />
                          </button>}
                        </div>
                      )}
                      {i === chat.turns.length - 1 && !busy && t.choices.length > 0 && (
                        <div className="options">
                          {t.choices.map((v, j) => (
                            <button key={j} onClick={() => choose(v)}>
                              {v}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                </article>
              ))}
              {sending && (
                <article aria-busy="true">
                  <div className="mine">
                    <small>
                      {sending.sources.map((s) => sourceName[s]).join(' + ')} · {when(sending.time)}
                    </small>
                    {visual && <Preview visual={visual} />}
                    <div>{sending.text}</div>
                  </div>
                  <div className="incoming" role="status">
                    <img src="/xiaozhi.png" alt="" />
                    <div>
                      <small>小知</small>
                      <div className="bubble live-bubble">
                        {sending.answer || busy}
                        <i aria-hidden="true" />
                      </div>
                    </div>
                  </div>
                </article>
              )}
              {chat && offer && (
                <Guide key={chat.id + ':' + chat.version} chat={chat} busy={!!busy}
                  submit={guide} dismiss={() => { setManual(false); setDismissed(ids => [...ids, chat.id]) }} />
              )}
              {busy && !sending && !panel && (
                <div className="working" role="status">
                  <LoaderCircle className="spin" />
                  {busy}
                </div>
              )}
              <div ref={end} />
            </div>
          </section>
        )}
        <div className="bottom">
          {!panel && err}
          {chat?.urgent || (chat && chat.turns.length >= 30) ? (
            <div className="stopped">
              <button className="outline" onClick={() => show('summary')}>
                <FileText />
                查看小结
              </button>
              <button className="primary" onClick={fresh}>
                <Plus />
                发起新问诊
              </button>
            </div>
          ) : (
            <>
              <div className="composer">
                {visual && !busy && (
                  <div className="attachment">
                    <img src={visual.frames[0]} alt="附件" />
                    <span>{visual.kind === 'video' ? '视频 · 4 帧' : '图片'} · 待确认</span>
                    <button aria-label="移除附件" onClick={() => attach(undefined)}>
                      <X size={16} />
                    </button>
                  </div>
                )}
                {modes.length > 0 && (
                  <div className="labels">
                    {modes.map((m) => (
                      <small key={m}>{sourceName[m]} · 已核对</small>
                    ))}
                    <button disabled={!!busy} onClick={clear}>
                      清空输入
                    </button>
                  </div>
                )}
                <textarea
                  ref={input}
                  aria-label="输入健康问题"
                  rows={2}
                  value={draft}
                  disabled={!!busy}
                  placeholder={
                    visual
                      ? '想了解画面中的什么内容？可以写明主题并要求图解或视频…'
                      : chat
                        ? '继续补充情况，或提出新的问题…'
                        : hint
                  }
                  onChange={(e) => {
                    write(e.target.value)
                    if (!e.target.value) setSources([])
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                      e.preventDefault()
                      send()
                    }
                  }}
                />
                <div className="tools">
                  <button
                    disabled={!!busy}
                    aria-label="语音输入"
                    title="语音输入"
                    onClick={() => show('voice')}
                  >
                    <AudioLines />
                    <span className="tool-name">语音输入</span>
                  </button>
                  <button
                    disabled={!!busy}
                    aria-label="上传报告"
                    title="上传报告"
                    onClick={() => show('report')}
                  >
                    <ImagePlus />
                    <span className="tool-name">上传报告</span>
                  </button>
                  <button
                    disabled={!!busy}
                    aria-label="图片与视频"
                    title="图片与视频"
                    onClick={() => show('visual')}
                  >
                    <Images />
                    <span className="tool-name">图片与视频</span>
                  </button>
                  <button
                    className="model"
                    title={(model?.name || '选择模型') + (web ? ' · 已开启联网检索' : '')}
                    disabled={!!busy}
                    onClick={() => show('consent')}
                  >
                    {web ? <Globe size={16} aria-label="已开启联网检索" /> : <Bot />}
                    <span>{model?.name || (mode === 'local' ? '本地引导' : '选择模型')}</span>
                    <ChevronDown size={14} />
                  </button>
                  {sending ? (
                    <button
                      className="send stop"
                      aria-label="停止生成"
                      title="停止生成"
                      onClick={() => active.current?.abort()}
                    >
                      <Square size={15} fill="currentColor" />
                    </button>
                  ) : (
                    <button
                      className="send"
                      aria-label="发送"
                      onClick={() => send()}
                      disabled={(!draft.trim() && !visual) || !!busy || !info}
                    >
                      {busy ? <LoaderCircle className="spin" /> : <ArrowUp />}
                    </button>
                  )}
                </div>
              </div>
            </>
          )}
          <footer>
            AI 内容仅供健康参考，不替代医生诊断。<span>如遇急症，请立即拨打 120。</span>
          </footer>
        </div>
      </main>
      {panel && (
        <Dialog title={captions[panel]} close={close}>
          {panel === 'consent' && (
            <Settings
              models={info?.models || []}
              current={mode}
              pending={pending}
              web={web}
              visual={visual}
              accept={accept}
              refresh={(models) => config((old) => old && { ...old, models })}
            />
          )}
          {panel === 'visual' && (
            <Picker
              add={(v) => {
                close()
                attach(v)
                input.current?.focus()
              }}
            />
          )}
          {panel === 'history' && (
            <HistoryList items={info?.history || []} open={openChat} remove={remove} />
          )}
          {(panel === 'report' || panel === 'voice') && (
            <Media
              kind={panel}
              done={(s) => {
                close()
                setSources((prev) => [...new Set([...prev, panel])])
                choose(s)
              }}
            />
          )}
          {panel === 'summary' && chat && <Summary chat={chat} transfer={startTransfer} />}
          {busy && (
            <p className="working">
              <LoaderCircle className="spin" />
              {busy}
            </p>
          )}
          {err}
        </Dialog>
      )}
    </div>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
