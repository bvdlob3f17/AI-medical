const demoData = {
  "caseText": "咳嗽三天",
  "guide": {
    "department": "呼吸内科",
    "signals": [
      "咳嗽"
    ],
    "question": "您是否有「流涕」的情况？",
    "next": {
      "yes": {
        "department": "呼吸内科",
        "signals": [
          "咳嗽",
          "流涕"
        ],
        "question": "您是否有「肌肉酸痛」的情况？",
        "next": {
          "yes": {
            "department": "发热门诊",
            "signals": [
              "咳嗽",
              "流涕",
              "肌肉酸痛"
            ]
          },
          "no": {
            "department": "呼吸内科",
            "signals": [
              "咳嗽",
              "流涕"
            ]
          },
          "unknown": {
            "department": "呼吸内科",
            "signals": [
              "咳嗽",
              "流涕"
            ]
          }
        }
      },
      "no": {
        "department": "呼吸内科",
        "signals": [
          "咳嗽"
        ],
        "question": "您是否有「发热」的情况？",
        "next": {
          "yes": {
            "department": "呼吸内科",
            "signals": [
              "咳嗽",
              "发热"
            ]
          },
          "no": {
            "department": "呼吸内科",
            "signals": [
              "咳嗽"
            ]
          },
          "unknown": {
            "department": "呼吸内科",
            "signals": [
              "咳嗽"
            ]
          }
        }
      },
      "unknown": {
        "department": "呼吸内科",
        "signals": [
          "咳嗽"
        ],
        "question": "您是否有「咳痰」的情况？",
        "next": {
          "yes": {
            "department": "呼吸内科",
            "signals": [
              "咳嗽",
              "咳痰"
            ]
          },
          "no": {
            "department": "呼吸内科",
            "signals": [
              "咳嗽"
            ]
          },
          "unknown": {
            "department": "呼吸内科",
            "signals": [
              "咳嗽"
            ]
          }
        }
      }
    }
  },
  "topics": {
    "cough": {
      "title": "咳嗽就诊前怎么记录",
      "source": "MedlinePlus",
      "url": "https://medlineplus.gov/ency/article/003072.htm",
      "revision": 1,
      "steps": [
        [
          "从什么时候开始",
          "记下第一次出现和持续的时间"
        ],
        [
          "咳嗽有什么特点",
          "是干咳还是有痰，何时更明显"
        ],
        [
          "补充其他情况",
          "带上伴随不适和近期用药记录"
        ]
      ],
      "reviewBy": "2027-12-31"
    },
    "report": {
      "title": "看懂检验报告",
      "source": "深圳市人民政府",
      "url": "https://www.sz.gov.cn/ztfw/ylws/wyw_183957/ywzsk_184570/content/mpost_11026644.html",
      "revision": 1,
      "steps": [
        [
          "找到项目",
          "核对检查项目和采样日期"
        ],
        [
          "连同单位看结果",
          "把数值和单位放在一起读"
        ],
        [
          "对照本次参考区间",
          "箭头只作提示，请医生结合情况解释"
        ]
      ],
      "reviewBy": "2027-12-31"
    },
    "pressure": {
      "title": "在家测量血压",
      "source": "美国心脏协会",
      "url": "https://www.heart.org/en/health-topics/high-blood-pressure/understanding-blood-pressure-readings/monitoring-your-blood-pressure-at-home",
      "revision": 1,
      "steps": [
        [
          "先安静休息",
          "测量前安静休息至少 5 分钟"
        ],
        [
          "让手臂有支撑",
          "上臂裸露，袖带中部与心脏同高"
        ],
        [
          "记下结果",
          "测量时不交谈，记录时间和读数"
        ]
      ],
      "reviewBy": "2027-12-31"
    },
    "sleep": {
      "title": "写一份睡眠日记",
      "source": "美国国家心肺血液研究所",
      "url": "https://www.nhlbi.nih.gov/resources/sleep-diary",
      "revision": 1,
      "steps": [
        [
          "起床后回顾",
          "记下昨晚入睡和今早起床的时间"
        ],
        [
          "标注夜间睡眠",
          "记录夜醒和醒来后的感受"
        ],
        [
          "补充白天状态",
          "记录困倦和咖啡因摄入情况"
        ]
      ],
      "reviewBy": "2027-12-31"
    }
  }
};
