export type Kind = 'report' | 'voice' | 'text' | 'image' | 'video'
export type Brief = { id: string; title: string; urgent: boolean; updated: number; version: number }
export type ModelInfo = { id: string; name: string; host: string; vision: boolean; local: boolean }
export type Resource = {
  has_image: boolean
  has_video: boolean
  revision: number
  sections: string[]
  key: string
  title: string
  steps: string[]
  url: string
  source: string
  score: number
  video: boolean
  web: 'off' | 'offline' | 'empty' | 'found'
  links: { title: string; url: string; excerpt?: string }[]
}
export type Info = {
  models: ModelInfo[]
  history: Brief[]
  cloud: boolean
  model: string
  triage: string
}
export type Turn = {
  saved_link?: string | null
  guide?: {
    learning?: Resource | null
    synced_at?: number | null
    text: string
    department: string | null
    signals: string[]
    answers: { symptom_id: string; answer: 'yes' | 'no' | 'unknown'; question: string }[]
    question: { symptom_id: string; text: string } | null
  } | null
  resource?: Resource | null
  model?: string | null
  request_id: string
  text: string
  sources: Kind[]
  answer: string
  question: string
  choices: string[]
  urgent: boolean
  engine: 'glm' | 'safety' | 'fallback' | 'local'
  time: number
}
export type Chat = Brief & {
  turns: Turn[]
  facts: { label: string; value: string; turn: number }[]
  link: string | null
  triage_offer: 'department' | 'visit' | 'progression' | null
}

export async function request<T>(path: string, data?: unknown, method?: string): Promise<T> {
  const file = data instanceof Blob
  const response = await fetch('/api/v1' + path, {
    method: method || (data ? 'POST' : 'GET'),
    headers: {
      'X-Zhiwen': '1',
      'Content-Type': file ? data.type : 'application/json',
      ...(file ? { 'X-Media-Consent': '1' } : {}),
    },
    body: file ? data : JSON.stringify(data),
    signal: AbortSignal.timeout(path.includes('/guide') || path.endsWith('/triage') ? 6000 : 65000),
  })
  const result = await response.json().catch(() => null)
  if (!response.ok || !result) throw new Error(result?.detail || '服务暂时不可用，请稍后再试。')
  return result
}

export async function toPCM(file: Blob) {
  if (file.size > 12 * 1024 * 1024) throw new Error('请上传 12 MB 以内的录音。')
  const ctx = new AudioContext({ sampleRate: 16000 })
  try {
    const decoded = await ctx.decodeAudioData(await file.arrayBuffer())
    if (decoded.duration > 61) throw new Error('录音请控制在 60 秒内。')
    const samples = decoded.getChannelData(0).subarray(0, 960000)
    const pcm = Int16Array.from(samples, (s) => Math.max(-1, Math.min(1, s)) * 32767)
    return new Blob([pcm.buffer], { type: 'audio/pcm' })
  } finally {
    await ctx.close()
  }
}

export const errorText = (e: unknown) =>
  e instanceof TypeError
    ? '无法连接服务，请检查网络和本机服务状态。'
    : e instanceof DOMException
      ? '请求超时或浏览器不支持该操作，请重试或改用文字。'
      : (e as Error).message
export const when = (t: number) =>
  new Date(t * 1000).toLocaleString('zh-CN', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
export const sourceName = {
  report: '报告文字',
  voice: '语音转写',
  text: '文字',
  image: '图片',
  video: '视频',
}

export type Outgoing = {
  web: boolean
  model_id?: string
  frames?: string[]
  text: string
  sources: Kind[]
  consent: true
  cloud: boolean
  version: number
  request_id: string
}

export async function streamTurn(
  id: string,
  body: Outgoing,
  signal: AbortSignal,
  show: (event: 'status' | 'delta', value: string) => void,
): Promise<Chat> {
  const send = () => fetch('/api/v1/chats/' + id + '/turns', {
    method: 'POST',
    signal,
    headers: {
      ...(body.frames?.length ? { 'X-Visual-Consent': '1' } : {}),
      ...(body.web ? { 'X-Search-Consent': '1' } : {}),
      Accept: 'text/event-stream',
      'X-Zhiwen': '1',
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(body),
  })
  let res = await send()
  // Only replay an explicitly refused admission, never an uncertain or partially read stream.
  if (res.status === 503 && res.headers.get('X-Zhiwen-Admission') === 'rejected') {
    const wait = Number(res.headers.get('Retry-After'))
    if (wait > 0 && wait <= 3) {
      await res.body?.cancel()
      show('status', '当前问诊较多，稍后自动重试一次。如有急症请立即联系急救。')
      await new Promise<void>((resolve, reject) => {
        signal.throwIfAborted()
        const abort = () => {
          clearTimeout(timer)
          reject(signal.reason)
        }
        const timer = setTimeout(() => {
          signal.removeEventListener('abort', abort)
          resolve()
        }, wait * 1000 + Math.random() * 400)
        signal.addEventListener('abort', abort, { once: true })
      })
      res = await send()
    }
  }
  if (!res.ok) {
    const reason = await res.json().catch(() => null)
    throw new Error(reason?.detail || '问诊请求失败，请稍后重试。')
  }
  const check = (value: Chat) => {
    if (value?.id !== id || !value.turns.some((t) => t.request_id === body.request_id))
      throw new Error('未能核对本轮回复，请查看问诊记录。')
    return value
  }
  if (res.headers.get('content-type')?.includes('application/json')) return check(await res.json())
  if (!res.body || !res.headers.get('content-type')?.includes('text/event-stream'))
    throw new Error('回复格式异常，请重试。')
  const reader = res.body.getReader()
  const decoder = new TextDecoder('utf-8', { fatal: true })
  let buffer = ''
  try {
    while (true) {
      const { value, done } = await reader.read()
      buffer += decoder.decode(value, { stream: !done })
      if (buffer.length > 2_000_000) throw new Error('回复过长，请重新发起问诊。')
      // The service sends SSE blocks with LF or CRLF. A UTF-8 character and
      // even an event delimiter can span multiple network reads.
      const frames = buffer.split(/\r?\n\r?\n/)
      buffer = frames.pop()!
      for (const frame of frames) {
        const lines = frame.split(/\r?\n/)
        const name = lines
          .find((l) => l.startsWith('event:'))
          ?.slice(6)
          .trim()
        if (!name || name === 'ping') continue
        const data = JSON.parse(
          lines
            .filter((l) => l.startsWith('data:'))
            .map((l) => l.slice(5).trimStart())
            .join('\n'),
        )
        if (name === 'error') throw new Error(data)
        if (name === 'done') return check(data)
        if ((name === 'status' || name === 'delta') && typeof data === 'string') show(name, data)
      }
      if (done) throw new Error('回复中断，已恢复草稿。请重试或查看问诊记录。')
    }
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}
