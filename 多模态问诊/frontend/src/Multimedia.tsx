import { useState, useEffect, useRef } from 'react'
import { Video, ImagePlus, Globe, RefreshCw, ArrowUpRight, Monitor, Eye, Check } from 'lucide-react'
import { request, errorText, type ModelInfo, type Resource } from './api'

export type Visual = { id: string; file: File; kind: 'image' | 'video'; frames: string[] }
function frame(source: HTMLVideoElement | HTMLImageElement, w: number, h: number) {
  if (!w || !h || w * h > 16000000 || Math.min(w, h) * Math.min(1, 1280 / Math.max(w, h)) < 8)
    throw new Error('请选择 1600 万像素以内的清晰画面。')
  const canvas = document.createElement('canvas')
  const scale = Math.min(1, 1280 / Math.max(w, h))
  canvas.width = Math.round(w * scale)
  canvas.height = Math.round(h * scale)
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = 'white'
  ctx.fillRect(0, 0, canvas.width, canvas.height)
  ctx.drawImage(source, 0, 0, canvas.width, canvas.height)
  let data = canvas.toDataURL('image/jpeg', 0.87)
  if (data.length > 1200000) data = canvas.toDataURL('image/jpeg', 0.68)
  if (data.length > 1200000) throw new Error('画面过大，请减小分辨率后重试。')
  return data
}
function ready(el: HTMLVideoElement, event: string) {
  return new Promise<void>((resolve, reject) => {
    const done = () => {
      clearTimeout(timer)
      el.removeEventListener(event, ok)
      el.removeEventListener('error', no)
    }
    const no = () => {
      done()
      reject(new Error('无法解码视频，请选择浏览器支持的 MP4 或 WebM。'))
    }
    const ok = () => {
      done()
      resolve()
    }
    const timer = setTimeout(no, 9000)
    el.addEventListener(event, ok)
    el.addEventListener('error', no)
  })
}
async function sample(file: File): Promise<Visual> {
  const video = ['video/mp4', 'video/webm'].includes(file.type)
  if (!video && !['image/jpeg', 'image/png', 'image/webp'].includes(file.type))
    throw new Error('不支持此文件格式。')
  if (file.size > (video ? 40 : 8) * 1024 * 1024) throw new Error('图片限 8 MB，视频限 40 MB。')
  const url = URL.createObjectURL(file)
  const frames: string[] = []
  const el = document.createElement('video')
  try {
    if (video) {
      el.muted = true
      el.playsInline = true
      el.preload = 'auto'
      const meta = ready(el, 'loadeddata')
      el.src = url
      await meta
      if (!Number.isFinite(el.duration) || el.duration > 60 || el.duration < 0.3)
        throw new Error('请选择时长在 0.3 到 60 秒间、含时长信息的短视频。')
      for (const pct of [0.08, 0.36, 0.64, 0.92]) {
        const seek = ready(el, 'seeked')
        el.currentTime = el.duration * pct
        await seek
        frames.push(frame(el, el.videoWidth, el.videoHeight))
      }
    } else {
      const img = new Image()
      img.src = url
      await img.decode()
      frames.push(frame(img, img.naturalWidth, img.naturalHeight))
    }
    return { file, frames, id: crypto.randomUUID(), kind: video ? 'video' : 'image' }
  } finally {
    el.removeAttribute('src')
    el.load()
    URL.revokeObjectURL(url)
  }
}

export function Preview({ visual }: { visual: Visual }) {
  const [url, set] = useState('')
  useEffect(() => {
    const src = URL.createObjectURL(visual.file)
    set(src)
    return () => URL.revokeObjectURL(src)
  }, [visual])
  return visual.kind === 'video' ? (
    <video className="original" controls playsInline preload="metadata" src={url || undefined} />
  ) : (
    <img className="original" alt="本次图片" src={visual.frames[0]} />
  )
}
export function Frames({ visual }: { visual: Visual }) {
  return (
    <div className="frame-strip">
      {visual.frames.map((src, i) => (
        <img alt={'待发送画面 ' + (i + 1)} key={i} src={src} />
      ))}
    </div>
  )
}
export function Picker({ add }: { add: (v: Visual) => void }) {
  const input = useRef<HTMLInputElement>(null)
  const [preview, set] = useState<Visual>()
  const [busy, loading] = useState(false)
  const [error, fail] = useState('')
  async function read(file: File) {
    set(undefined)
    loading(true)
    fail('')
    try {
      set(await sample(file))
    } catch (e) {
      fail(errorText(e))
    } finally {
      loading(false)
    }
  }
  return (
    <>
      <p>
        支持 JPG、PNG、WebP 图片（8 MB 以内），或 MP4、WebM 短视频（60 秒、40 MB
        以内）。请先遮挡身份信息，仅使用虚构素材。
      </p>
      <input
        ref={input}
        aria-label="选择图片或视频"
        type="file"
        accept="image/jpeg,image/png,image/webp,video/mp4,video/webm"
        hidden
        onChange={(e) => {
          const f = e.target.files?.[0]
          if (f) void read(f)
          e.target.value = ''
        }}
      />
      {busy && <p role="status">正在浏览器内处理画面…</p>}
      {error && <p role="alert">{error}</p>}
      {preview && (
        <>
          <Preview visual={preview} />
          {preview.kind === 'video' && <Frames visual={preview} />}
        </>
      )}
      <p className="notice">
        图片会缩放重编码，视频只取 4
        帧，不含声音。确认发送前仅在浏览器内预览。画面可能遗漏细节，不能用于诊断。
      </p>
      <div className="actions">
        <button
          className={preview ? 'outline' : 'primary'}
          disabled={busy}
          onClick={() => input.current?.click()}
        >
          <ImagePlus />
          {preview ? '重新选择' : '选择图片或视频'}
        </button>
        {preview && (
          <button className="primary" onClick={() => add(preview)}>
            加入提问
          </button>
        )}
      </div>
    </>
  )
}

export function Settings({
  models,
  current,
  web,
  visual,
  pending,
  accept,
  refresh,
}: {
  models: ModelInfo[]
  current?: string
  web: boolean
  visual?: Visual
  pending: boolean
  accept: (id: string, web: boolean) => void
  refresh: (m: ModelInfo[]) => void
}) {
  const [id, select] = useState(
    (visual
      ? models.find((m) => m.id === current && m.vision)?.id || models.find((m) => m.vision)?.id
      : current || models[0]?.id) || 'local',
  )
  const [search, toggle] = useState(web)
  const [status, info] = useState('')
  const [busy, set] = useState(false)
  const selected = models.find((m) => m.id === id)
  const localDiscovery = location.protocol === 'http:' && ['127.0.0.1', 'localhost'].includes(location.hostname)
  async function scan() {
    set(true)
    try {
      if (!localDiscovery) {
        const data = await request<{ models: ModelInfo[] }>('/bootstrap')
        refresh(data.models)
        info('可用模型列表已更新。')
        return
      }
      const data = await request<{ models: ModelInfo[]; detected: number }>('/models/discover', {})
      refresh(data.models)
      info(
        data.detected
          ? '已找到 ' + data.detected + ' 个本机对话模型。'
          : '目录已刷新。未发现可用的本机 Ollama 对话模型。',
      )
    } catch (e) {
      info(errorText(e))
    } finally {
      set(false)
    }
  }
  return (
    <>
      <p>
        请仅使用成人虚构资料。问诊文字在最后一次问答 7
        天后过期，可从记录中删除。语音和报告识别在本机服务完成。
      </p>
      <div className="model-title">
        <b>选择模型</b>
        <button disabled={busy} onClick={() => void scan()}>
          <RefreshCw size={14} className={busy ? 'spin' : ''} />
          {localDiscovery ? '刷新并发现本机模型' : '刷新模型列表'}
        </button>
      </div>
      <div className="model-grid">
        {models.map((m) => (
          <button
            key={m.id}
            onClick={() => select(m.id)}
            aria-pressed={id === m.id}
            disabled={!!visual && !m.vision}
          >
            <span>{m.name}</span>
            {m.vision ? <Eye size={15} /> : <Monitor size={15} />}
            <small>
              {m.local ? '本机 · ' : ''}
              {m.vision ? '图片与视频帧' : '仅文字'}
            </small>
            {id === m.id && <Check size={16} />}
          </button>
        ))}
      </div>
      {!models.length && <p>当前可用本地文字引导。{localDiscovery && '可在服务端配置模型，或启动本机 Ollama 后刷新。'}</p>}
      {status && <small role="status">{status}</small>}
      {selected && (
        <p className="notice">
          使用 {selected.name} 时，{selected.host} 将收到本轮文字及本会话最近 6
          轮同模型已授权文字。切换模型不会发送其他模型的历史。
          {visual ? '还会发送下方确认的画面，接收方按其服务规则处理。' : ''}
        </p>
      )}
      {visual && (
        <>
          <Frames visual={visual} />
          <p>本次仅发送 {visual.frames.length} 张画面。原文件不上传，问诊记录不保存画面。</p>
        </>
      )}
      <label className="search-toggle">
        <Globe size={17} />
        同步检索 MedlinePlus
        <input type="checkbox" checked={search} onChange={(e) => toggle(e.target.checked)} />
      </label>
      <small>
        可选。仅发送匹配的预设英文主题词，可能透露健康主题。关闭时仍可使用本地知识库。模型和检索选择在本页后续问答中生效，刷新后需重新选择。
      </small>
      <div className="actions">
        {!visual && (
          <button className="outline" onClick={() => accept('local', search)}>
            同意，{search ? '本地引导并联网' : pending ? '仅本地发送' : '仅本地引导'}
          </button>
        )}
        {selected && (
          <button
            className="primary"
            disabled={busy || (!!visual && !selected.vision)}
            onClick={() => accept(id, search)}
          >
            {pending ? (visual ? '同意发送画面与文字' : '同意并发送') : '使用此模型'}
          </button>
        )}
        {visual && !selected && <p role="alert">请先接入可用的视觉模型，或移除附件。</p>}
      </div>
    </>
  )
}

export function Learning({ item }: { item: Resource }) {
  const [video, switchTo] = useState(item.video)
  const [broken, setBroken] = useState(false)
  const url = '/api/v1/library/' + item.key
  return (
    <section className="learning" aria-label="相关学习资料">
      <div className="learn-head">
        <b>[1] {item.title}</b>
        {item.has_image && item.has_video && (
          <button
            onClick={() => {
              setBroken(false)
              switchTo(!video)
            }}
          >
            {video ? <ImagePlus size={15} /> : <Video size={15} />}
            {video ? '看图解' : '看视频'}
          </button>
        )}
      </div>
      {!item.has_image && !item.has_video ? null : broken ? (
        <p role="status">资料暂时无法加载，请参考下方来源。</p>
      ) : video ? (
        <video
          onError={() => setBroken(true)}
          src={url + '/video'}
          poster={item.has_image ? url + '/image' : undefined}
          controls
          playsInline
          preload="metadata"
          aria-label={item.title}
        />
      ) : (
        <a target="_blank" rel="noreferrer" href={url + '/image'}>
          <img onError={() => setBroken(true)} src={url + '/image'} alt={item.steps.join('。')} />
        </a>
      )}
      <div className="source">
        [1] 本地知识库 · v{item.revision} ·{' '}
        <a target="_blank" href={item.url} rel="noreferrer">
          {item.source}
          <ArrowUpRight size={13} />
        </a>
      </div>
      <details style={{ fontSize: 14, lineHeight: 1.8, marginTop: 6 }}>
        <summary style={{ cursor: 'pointer' }}>查看引用段落</summary>
        {item.steps.map((step, i) => (
          <p key={i}>
            <strong>{item.sections[i]}</strong>　{step}
          </p>
        ))}
      </details>
      {item.web === 'found' && (
        <div className="source">
          MedlinePlus 检索（英文）
          {item.links.map((x, i) => (
            <div key={x.url}>
              <a target="_blank" rel="noreferrer" href={x.url}>
                [{i + 2}] {x.title}
                <ArrowUpRight size={13} />
              </a>
              {x.excerpt && (
                <details>
                  <summary>查看英文原文节选</summary>
                  <p lang="en">{x.excerpt}</p>
                </details>
              )}
            </div>
          ))}
        </div>
      )}
      {item.web === 'offline' && <small>联网检索暂不可用，已使用本地资料。</small>}
      {item.web === 'empty' && <small>联网未找到匹配来源，仅显示本地资料。</small>}
    </section>
  )
}
