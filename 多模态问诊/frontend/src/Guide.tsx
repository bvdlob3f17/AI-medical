import { useState } from 'react'
import { ArrowRight, Navigation, PencilLine } from 'lucide-react'
import { when, type Chat } from './api'

const labels = { yes: '有', no: '没有', unknown: '不确定' }
type Props = {
  chat: Chat
  busy: boolean
  dismiss: () => void
  submit: (path: string, data: Record<string, string>) => void
}
export default function Guide({ chat, busy, dismiss, submit }: Props) {
  const guide = chat.turns.at(-1)?.guide
  const [editing, edit] = useState(false)
  const [text, setText] = useState(() => {
    // 再次选科从上次核对后的文字继续，避免带回用户已删去的原话。
    let parts: string[] = []
    for (const turn of chat.turns) {
      if (turn.guide) parts = [turn.guide.text]
      else parts.push(turn.text)
    }
    return parts.join('；')
  })
  const reviewing = !chat.link && (!guide || editing)
  const reason = chat.triage_offer === 'progression' ? '你提到了症状变化，如果准备就医，可以先选科。'
    : chat.triage_offer === 'visit' ? '如果打算就医，可以先了解就诊科室。' : ''
  const tooLong = text.length > 1000
  return (
    <aside className="route-card" aria-label="智慧导诊建议" aria-busy={busy}>
      <div className="route-icon"><Navigation size={19} /></div>
      <div className="guide-content">
        <div className="guide-bar">
          <b>智慧导诊 · {chat.link ? '已接续' : '快速选科'}</b>
          {!chat.link && !reviewing && (
            <button disabled={busy} onClick={() => edit(true)}><PencilLine size={14} />修改描述</button>
          )}
          {reviewing && !guide && <button disabled={busy} onClick={dismiss}>暂不需要</button>}
        </div>
        {reviewing ? (
          <>
            {reason && <p>{reason}</p>}
            <label>
              <span>核对自述，删去身份信息</span>
              <textarea rows={text.length > 65 ? 4 : 2} aria-label="选科描述" value={text}
                disabled={busy} onChange={e => setText(e.target.value)} />
            </label>
            {tooLong && <p role="alert" className="guide-limit">当前 {text.length} 字，请精简到 1000 字以内。</p>}
            <p>只将上方文字交给本机导诊服务。结果随问诊保存，不另建导诊记录，不调用模型或定位。</p>
            <div className="route-actions">
              <button disabled={busy || !text.trim() || tooLong} className="primary"
                onClick={() => submit('guide', { text })}>
                {guide ? '同意并重新选科' : '同意并查看科室'}<ArrowRight size={16} />
              </button>
              {guide && <button disabled={busy} onClick={() => { setText(guide.text); edit(false) }}>取消修改</button>}
            </div>
          </>
        ) : (
          <>
            {guide?.department && (
              <div className="guide-dept">
                <strong>{guide.department}</strong>
                <span>{guide.synced_at ? '完整导诊结果' : '根据' + guide.signals.join('、') + '初步匹配'}，请以医院分诊为准。</span>
              </div>
            )}
            {guide && !guide.department && <p>还无法判断科室。请{chat.link ? '在完整导诊里' : '点“修改描述”，'}补充哪里不舒服、持续了多久。</p>}
            {guide?.learning && (
              <details>
                <summary>相关科普 · {guide.learning.title}</summary>
                {guide.learning.steps.map((line, index) => <p key={index}><b>{guide.learning!.sections[index]}</b>　{line}</p>)}
                <a href={guide.learning.url} target="_blank" rel="noopener noreferrer">来源 · {guide.learning.source} · v{guide.learning.revision}</a>
              </details>
            )}
            {guide && chat.link && (
              <div className="guide-sync">
                <small>{guide.synced_at ? '已更新 · ' + when(guide.synced_at) : '仅同步科室与急危提示'}</small>
                <button disabled={busy} onClick={() => submit('guide/sync', {})}>更新科室</button>
              </div>
            )}
            {guide && (
              <details>
                <summary>选科时的描述{guide.answers.length ? '和 ' + guide.answers.length + ' 次补充' : ''}</summary>
                <p>{guide.text}</p>
                {guide.answers.map(a => <p key={a.symptom_id}>{a.question} {labels[a.answer]}</p>)}
              </details>
            )}
            {guide?.question && !chat.link && (
              <div className="guide-question">
                <div>{guide.question.text} <small>选答</small></div>
                <div className="route-actions">
                  {Object.entries(labels).map(([key, label]) => (
                    <button disabled={busy} key={key} onClick={() => submit('guide/answer',
                      { symptom_id: guide.question!.symptom_id, answer: key })}>{label}</button>
                  ))}
                </div>
              </div>
            )}
            <div className="guide-next">
              <p>{chat.link ? '完整导诊已保存，可继续查找医院或补充情况。'
                : '查医院和模拟挂号需另存自述与选答。继续导诊可能调用外部模型和地图，仅限虚构病例。'}</p>
              <button className="primary" disabled={busy}
                onClick={() => submit('triage', { text: guide?.text || '' })}>
                {chat.link ? '继续完整导诊' : '保存并打开完整导诊'}<ArrowRight size={15} />
              </button>
            </div>
          </>
        )}
      </div>
    </aside>
  )
}
