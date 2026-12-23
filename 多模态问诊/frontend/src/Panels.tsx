import { useEffect, useRef, useState, type ReactNode } from 'react'
import {
  ArrowUpRight,
  ClipboardCheck,
  Copy,
  Check,
  FileAudio2,
  FileImage,
  History,
  Mic,
  Search,
  Square,
  Trash2,
  X,
} from 'lucide-react'
import { type Chat, type Brief, request, when, toPCM, errorText, sourceName } from './api'

export function Dialog({
  title,
  close,
  children,
}: {
  title: string
  close: () => void
  children: ReactNode
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    ref.current?.showModal()
  }, [])
  return (
    <dialog
      ref={ref}
      onCancel={(e) => {
        e.preventDefault()
        close()
      }}
      aria-label={title}
    >
      <div className="modalhead">
        <h2>{title}</h2>
        <button aria-label="关闭" onClick={close}>
          <X size={21} />
        </button>
      </div>
      <div className="modalcontent">{children}</div>
    </dialog>
  )
}

export function Media({ kind, done }: { kind: 'report' | 'voice'; done: (s: string) => void }) {
  const fileRef = useRef<HTMLInputElement>(null)
  const rec = useRef<MediaRecorder | null>(null)
  const [seconds, tick] = useState(0)
  const [stage, setStage] = useState<'idle' | 'requesting' | 'recording' | 'busy' | 'confirm'>('idle')
  const [words, setWords] = useState('')
  const [error, fail] = useState('')
  const [preview, previewFile] = useState('')
  const mounted = useRef(true)
  const voice = kind === 'voice'
  useEffect(
    () => () => {
      mounted.current = false
      rec.current?.stream.getTracks().forEach((t) => t.stop())
    },
    [],
  )
  useEffect(
    () => () => {
      if (preview) URL.revokeObjectURL(preview)
    },
    [preview],
  )
  useEffect(() => {
    if (stage !== 'recording') return
    const clock = setInterval(() => tick((n) => n + 1), 1000)
    const stop = setTimeout(() => {
      if (rec.current?.state === 'recording') rec.current.stop()
    }, 60000)
    return () => {
      clearInterval(clock)
      clearTimeout(stop)
    }
  }, [stage])

  async function parse(file: Blob) {
    setStage('busy')
    fail('')
    try {
      if (!voice && file.size > 8 * 1024 * 1024) throw new Error('图片不能超过 8 MB。')
      if (!voice && !['image/jpeg', 'image/png'].includes(file.type))
        throw new Error('请选择 JPG 或 PNG 文件。')
      const data = voice ? await toPCM(file) : file
      if (!mounted.current) return
      const result = await request<{ text: string }>('/media/' + kind, data)
      if (!mounted.current) return
      previewFile(URL.createObjectURL(file))
      setWords(result.text)
      setStage('confirm')
    } catch (e) {
      setStage('idle')
      fail(errorText(e))
    }
  }

  async function record() {
    setStage('requesting')
    fail('')
    let stream: MediaStream | undefined
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (!mounted.current) {
        stream.getTracks().forEach((t) => t.stop())
        return
      }
      const recorder = new MediaRecorder(stream)
      rec.current = recorder
      const chunks: Blob[] = []
      recorder.ondataavailable = (e) => chunks.push(e.data)
      recorder.onstop = () => {
        recorder.stream.getTracks().forEach((t) => t.stop())
        if (mounted.current) void parse(new Blob(chunks, { type: recorder.mimeType }))
      }
      recorder.start()
      tick(0)
      setStage('recording')
    } catch {
      stream?.getTracks().forEach((t) => t.stop())
      setStage('idle')
      fail('未能启用麦克风。请允许录音权限，或选择已有的音频。')
    }
  }

  return (
    <>
      <p>
        {voice
          ? '普通话录音，最长 60 秒，文件不超过 12 MB。'
          : '请遮挡姓名和证件信息。支持 JPG、PNG，最大 8 MB。仅提取印刷文字，不分析病灶或影像。'}
      </p>
      <p className="notice">
        开始录音或选择文件即同意在本机服务识别。原文件不保存，核对文字后才会加入输入框。
      </p>
      {error && <p role="alert">{error}</p>}
      {stage === 'idle' && (
        <div className="actions">
          <input
            ref={fileRef}
            type="file"
            aria-label="选择文件"
            hidden
            accept={voice ? 'audio/*' : 'image/jpeg,image/png'}
            onChange={(e) => {
              const file = e.target.files?.[0]
              if (file) void parse(file)
              e.target.value = ''
            }}
          />
          <button className={voice ? 'outline' : 'primary'} onClick={() => fileRef.current?.click()}>
            {voice ? <FileAudio2 /> : <FileImage />}
            {voice ? '选择音频' : '选择报告图片'}
          </button>
          {voice && (
            <button className="primary" onClick={record}>
              <Mic />
              开始录音
            </button>
          )}
        </div>
      )}
      {stage === 'requesting' && <p>等待麦克风授权…</p>}
      {stage === 'recording' && (
        <button className="primary" onClick={() => rec.current?.stop()}>
          <Square fill="currentColor" />
          结束录音 · {seconds}s
        </button>
      )}
      {stage === 'busy' && <p role="status">正在本地识别…</p>}
      {stage === 'confirm' && (
        <>
          {voice ? (
            <audio src={preview} controls />
          ) : (
            <img className="preview" src={preview} alt="报告原图" />
          )}
          <label>
            核对{sourceName[kind]}，请特别检查数值、单位和否定词
            <textarea rows={6} value={words} onChange={(e) => setWords(e.target.value)} />
          </label>
          {words.length > 3000 && <p role="alert">请精简至 3000 字以内，保留相关内容。</p>}
          <div className="actions">
            <button className="outline" onClick={() => setStage('idle')}>
              重新选择
            </button>
            <button
              className="primary"
              disabled={!words.trim() || words.length > 3000}
              onClick={() => done(words.trim())}
            >
              <Check />
              确认加入
            </button>
          </div>
        </>
      )}
    </>
  )
}

export function HistoryList({
  items,
  open,
  remove,
}: {
  items: Brief[]
  open: (s: string) => void
  remove: (s: string) => void
}) {
  const [query, filter] = useState('')
  const [pending, set] = useState('')
  const rows = items.filter((item) => item.title.includes(query.trim()))
  return (
    <>
      <label className="search">
        <Search size={18} />
        <input
          type="search"
          placeholder="搜索问诊标题"
          value={query}
          onChange={(e) => filter(e.target.value)}
        />
      </label>
      <p className="subtle">仅此浏览器可见，最后一次对话后保留 7 天。</p>
      {!rows.length && (
        <div className="empty">
          <History />
          {query ? '没有匹配的问诊' : '还没有问诊记录'}
        </div>
      )}
      {rows.map((x) => (
        <div key={x.id} className="history-row">
          <button onClick={() => open(x.id)}>
            <b>{x.title}</b>
            <small>
              {when(x.updated)}
              {x.urgent ? ' · 急危提示' : ''}
            </small>
          </button>
          {pending === x.id ? (
            <>
              <button className="danger" onClick={() => remove(x.id)}>
                确认删除
              </button>
              <button onClick={() => set('')}>取消</button>
            </>
          ) : (
            <button aria-label="删除记录" onClick={() => set(x.id)}>
              <Trash2 size={17} />
            </button>
          )}
        </div>
      ))}
      <p className="subtle">删除这里的记录不会删除已转交的导诊会话。</p>
    </>
  )
}

export function Summary({ chat, transfer }: { chat: Chat; transfer: () => void }) {
  const [copied, set] = useState('')
  const text = [
    '个人问诊小结 · 自述待核对',
    ...chat.facts.map((f) => f.label + '（第' + f.turn + '轮） ' + f.value),
    '咨询原文',
    ...chat.turns.map((t, i) => i + 1 + '. ' + t.text),
    '仅供沟通，不能替代诊断。',
  ].join('\n')
  return (
    <>
      <p className="notice">
        按原话提取的线索，可能有遗漏或误识别。请对照每轮原文核实，并以医生判断为准。
      </p>
      {chat.facts.map((f, i) => (
        <div className="fact" key={i}>
          <span>{f.label}</span>
          <b>{f.value}</b>
          <small>第 {f.turn} 轮</small>
        </div>
      ))}
      <details>
        <summary>咨询原文（{chat.turns.length} 轮）</summary>
        {chat.turns.map((t, i) => (
          <p key={i}>
            {i + 1}. {t.text}
          </p>
        ))}
      </details>
      <div className="actions">
        <button
          className="outline"
          onClick={() =>
            navigator.clipboard
              .writeText(text)
              .then(() => set('已复制'))
              .catch(() => set('复制失败'))
          }
        >
          {copied ? <ClipboardCheck /> : <Copy />}
          {copied || '复制小结'}
        </button>
        {!chat.urgent && (
          <button className="primary" onClick={transfer}>
            智慧导诊
            <ArrowUpRight />
          </button>
        )}
      </div>
    </>
  )
}
