import { ArrowUpRight, RefreshCw, Sparkles, MessageCircleMore } from 'lucide-react'
import { useState } from 'react'

const topics = [
  ['症状咨询', '哪里不舒服', '请说说哪里不舒服、持续了多久，以及最近有哪些变化…'],
  ['报告解读', '读懂检查指标', '输入报告的指标、结果、单位和参考区间，或上传报告图片…'],
  ['用药咨询', '了解用药常识', '请输入药品名称和想了解的用药问题…'],
  ['健康管理', '改善日常习惯', '想了解睡眠、饮食、运动等方面的哪些问题？'],
]
const samples = [
  [
    '最近总是睡不好，白天没精神怎么办？',
    '咳嗽好几天了，需要去医院吗？',
    '怎么在家测血压？给我看看视频。',
    '久坐后肩颈酸痛，有什么缓解方法？',
    '吃不同的感冒药，需要注意什么？',
    '怎么看懂体检报告？可以给我图解吗？',
  ],
  [
    '这几天喉咙干痒、咳嗽，应该注意什么？',
    '最近一到下午就头痛，要记录哪些情况？',
    '吃完饭总觉得胃胀是怎么回事？',
    '早上起来鼻塞、打喷嚏，需要看医生吗？',
    '最近经常头晕，就诊前要准备什么？',
    '眼睛容易干涩，平时怎么护理？',
  ],
  [
    '血常规里的箭头代表什么？',
    '报告上的空腹血糖和糖化血红蛋白有什么区别？',
    '怎么看懂体检报告的参考区间？',
    '体检发现转氨酶偏高，该向医生咨询什么？',
    '胆固醇有好几项，分别是什么意思？',
    '复查时需要带哪些报告？',
  ],
  [
    '如何判断两种药的成分有没有重复？',
    '忘记服药后要向药师确认哪些事？',
    '药品说明书的禁忌和慎用有什么区别？',
    '服药期间哪些情况需要联系医生？',
    '药物过敏史该怎么记录？',
    '怎么看药品的储存要求？',
  ],
  [
    '最近总是睡不好，白天没精神怎么办？',
    '久坐办公，应该怎么安排活动？',
    '怎样记录每天的睡眠情况？',
    '怎么在家记录血压才准确？',
    '上班族如何搭配午餐？',
    '每天散步时需要注意什么？',
  ],
]

function Artwork({ idx }: { idx: number }) {
  const colors = [
    ['#66eed7', '#009c93'],
    ['#82cdff', '#4777f4'],
    ['#ffbc73', '#ff7357'],
    ['#b6acff', '#7961ea'],
  ][idx]
  const id = 'tone' + idx
  const fill = 'url(#' + id + ')'
  return (
    <svg className="art" viewBox="0 0 64 64" fill="none" aria-hidden="true">
      <defs>
        <linearGradient id={id} x1="0" y1="0" x2=".8" y2="1">
          <stop stopColor={colors[0]} />
          <stop offset="1" stopColor={colors[1]} />
        </linearGradient>
      </defs>
      {idx === 0 && (
        <g strokeLinecap="round">
          <path d="M21 34v5c0 21 28 21 28 0v-5" stroke={colors[1]} strokeWidth="5" />
          <path d="M14 11H9v10c0 19 25 19 25 0V11h-5" stroke={fill} strokeWidth="6" />
          <path d="M15 9v5m13-5v5" stroke="#057f81" strokeWidth="6" />
          <circle cx="49" cy="28" r="11" fill={fill} />
          <circle cx="49" cy="28" r="5.5" fill="#e8fffa" />
        </g>
      )}
      {idx === 1 && (
        <g transform="rotate(-9 32 32)">
          <rect x="9" y="9" width="40" height="46" rx="7" fill={fill} />
          <rect x="14" y="14" width="30" height="36" rx="4" fill="#f7fcff" />
          <rect x="20" y="6" width="18" height="10" rx="4" fill={fill} />
          <path
            d="M20 24h17M20 31h10M20 38h6"
            stroke="#92c8ff"
            strokeWidth="3.5"
            strokeLinecap="round"
          />
          <path d="m48 47 6 8" stroke="#386ede" strokeWidth="6" strokeLinecap="round" />
          <circle cx="42" cy="40" r="10" fill="#e2f7ff" stroke={fill} strokeWidth="5" />
        </g>
      )}
      {idx === 2 && (
        <g>
          <g transform="rotate(37 26 31)">
            <rect x="13" y="5" width="26" height="51" rx="13" fill={fill} />
            <path d="M13 30h26v13a13 13 0 0 1-26 0z" fill="#ffe3b5" />
            <path d="M19 24v-5q0-6 6-7" stroke="#fff4dc" strokeWidth="3" strokeLinecap="round" />
          </g>
          <circle cx="46" cy="43" r="12" fill={fill} stroke="#fff6e7" strokeWidth="2" />
          <path d="m40 49 11-12" stroke="#ffeac6" strokeWidth="2.7" strokeLinecap="round" />
        </g>
      )}
      {idx === 3 && (
        <g>
          <path
            d="M32 55C23 49 6 36 6 23 6 9 23 3 32 16 42 3 58 9 58 23c0 13-17 26-26 32Z"
            fill={fill}
          />
          <path
            d="M13 30h10l5-9 7 19 5-10h11"
            stroke="#fff"
            strokeWidth="3.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </g>
      )}
    </svg>
  )
}

export default function Welcome({
  onPick,
  onReport,
}: {
  onPick: (value: string, placeholder?: string) => void
  onReport: () => void
}) {
  const [category, setCategory] = useState(0)
  const [page, setPage] = useState(0)
  return (
    <div className="welcome">
      <div className="hero">
        <div className="robot">
          <i />
          <img src="/xiaozhi.png" alt="" />
          <span>+</span>
          <b>+</b>
        </div>
        <div>
          <h1>
            你好，我是<span>小知</span>
            <Sparkles fill="currentColor" strokeWidth={1.2} />
          </h1>
          <p>你的 AI 健康助手，今天想咨询什么？</p>
        </div>
      </div>
      <div className="topics">
        {topics.map(([title, desc, hint], i) => (
          <button
            key={title}
            aria-pressed={category === i + 1}
            onClick={() => {
              setCategory(i + 1)
              setPage(0)
              onPick('', hint)
              if (i === 1) onReport()
            }}
          >
            <Artwork idx={i} />
            <span>
              <b>{title}</b>
              <small>{desc}</small>
            </span>
          </button>
        ))}
      </div>
      <div className="samples">
        <div className="sample-head">
          <b>
            <MessageCircleMore size={18} />
            {category ? topics[category - 1][0] : '试试这样问'}
          </b>
          <button onClick={() => setPage(1 - page)}>
            <RefreshCw size={14} />
            换一换
          </button>
        </div>
        {samples[category].slice(page * 3, page * 3 + 3).map((s) => (
          <button key={s} className="example" onClick={() => onPick(s)}>
            {s}
            <ArrowUpRight size={17} />
          </button>
        ))}
      </div>
    </div>
  )
}
