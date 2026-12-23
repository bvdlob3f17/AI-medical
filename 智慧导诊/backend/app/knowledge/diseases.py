"""疾病知识库（演示级）：疾病—症状条件概率、ICD-10、科室、急诊分级、分级诊疗层级、宣教内容。

DSL: id|名称|ICD-10|科室|急诊级别(1-4)|层级|先验|症状:概率;...|人群|建议检查|概述|护理与预防|用药安全
层级: community 社区 / secondary 二级 / tertiary 三级综合 / specialty 三级专科
人群: any F M FA(育龄女) FE(中老年女) ME(中老年男) child infant elder adult
内容仅为健康科普参考，不能替代医生诊断。
"""
from __future__ import annotations

_RAW = """
common_cold|普通感冒|J00|呼吸内科|4|community|0.12|runny_nose:.8;nasal_congestion:.7;sneeze:.5;sore_throat:.5;cough:.5;fever:.25;fatigue:.3|any|血常规(必要时)|由病毒感染引起的上呼吸道自限性疾病，常有鼻塞流涕、咽痛、轻咳，多数 5-7 天自愈。|多饮水、休息、保持室内通风；注意手卫生，流行季少去人群密集处。|以对症治疗为主，抗生素对病毒无效，避免自行滥用；儿童禁用成人复方感冒药，慎用含伪麻黄碱药物。
influenza|流行性感冒|J11|发热门诊|3|community|0.06|fever:.95;muscle_pain:.8;fatigue:.8;cough:.7;sore_throat:.5;headache:.5;chills:.6;runny_nose:.3|any|流感病毒抗原/核酸、血常规|由流感病毒引起，起病急，高热、全身酸痛、乏力明显，高危人群易出现肺炎。|居家隔离休息、补液；每年接种流感疫苗；戴口罩勤洗手。|发病 48 小时内抗病毒治疗效果更好，需遵医嘱；退热药避免重复叠加，儿童避免使用阿司匹林。
acute_bronchitis|急性支气管炎|J20|呼吸内科|4|community|0.05|cough:.95;sputum:.7;fever:.3;chest_pressure:.2;wheeze:.15;sore_throat:.2|any|胸部X线、血常规|多由病毒或细菌感染引起，以咳嗽、咳痰为主要表现，病程常 2-3 周。|多饮温水，避免烟雾刺激；戒烟；咳嗽超过 3 周需复查。|祛痰止咳药遵医嘱使用；细菌感染证据明确时才使用抗生素。
pneumonia|肺炎|J18|呼吸内科|3|secondary|0.05|fever:.9;cough:.9;sputum:.75;dyspnea:.4;chest_pain:.3;chills:.4;fatigue:.4|any|胸部X线/CT、血常规、CRP、痰培养|肺实质的感染性炎症，表现为发热、咳嗽、咳脓痰，重者出现呼吸困难。|卧床休息、补液；老年人及慢病患者建议接种肺炎球菌疫苗；出现气促需及时就医。|需明确病原后规范使用抗感染药物，足疗程；不要自行停药。
asthma|支气管哮喘|J45|哮喘门诊|3|secondary|0.025|wheeze:.9;dyspnea:.8;cough:.6;chest_pressure:.6|any|肺功能、呼出气一氧化氮、过敏原检测|慢性气道炎症性疾病，反复发作性喘息、气促、胸闷和咳嗽，夜间及清晨加重。|避免接触过敏原和冷空气；规范吸入治疗；随身携带急救吸入剂。|吸入激素需长期规律使用，用后漱口；缓解药不能代替控制药。
copd|慢性阻塞性肺疾病|J44|呼吸内科|3|secondary|0.02|cough:.85;sputum:.7;dyspnea:.75;wheeze:.4;fatigue:.3|elder|肺功能、胸部CT|长期吸烟等导致的气流受限疾病，表现为慢性咳嗽、咳痰、活动后气短。|戒烟是关键；呼吸康复训练；接种流感疫苗。|长效支气管扩张剂需规律使用，急性加重期遵医嘱调整。
tuberculosis|肺结核|A15|结核科|3|specialty|0.008|cough:.85;night_sweat:.6;fever:.6;weight_loss:.55;hemoptysis:.35;fatigue:.5|any|胸部CT、痰抗酸杆菌、结核感染T细胞检测|结核分枝杆菌引起的慢性呼吸道传染病，咳嗽超过 2 周伴低热盗汗应警惕。|按疗程规律服药，居家期间佩戴口罩、通风；密切接触者筛查。|抗结核治疗至少 6 个月，需定期监测肝功能，切忌自行停药。
pharyngitis|急性咽炎/扁桃体炎|J03|耳鼻咽喉科|4|community|0.07|sore_throat:.98;fever:.45;dysphagia:.3;cough:.25;hoarse:.15|any|咽拭子、血常规、链球菌抗原|咽部及扁桃体黏膜急性炎症，咽痛明显，可伴发热。|清淡饮食、多饮水，避免辛辣刺激；少说话让咽部休息。|细菌性感染才需抗生素，应遵医嘱；含片仅缓解症状。
allergic_rhinitis|过敏性鼻炎|J30|鼻科|4|community|0.05|sneeze:.9;runny_nose:.85;nasal_congestion:.75;eye_itch:.4|any|过敏原检测、鼻内镜|接触过敏原后出现阵发性喷嚏、清水样涕、鼻塞和鼻痒。|避免尘螨、花粉等过敏原；清洗鼻腔；室内除螨。|鼻用激素和抗组胺药需规律使用，避免长期使用血管收缩剂滴鼻。
sinusitis|急性鼻窦炎|J01|鼻科|4|community|0.03|nasal_congestion:.85;runny_nose:.8;headache:.5;fever:.2|any|鼻内镜、鼻窦CT|鼻窦黏膜炎症，表现为鼻塞、脓涕、面部胀痛。|生理盐水冲洗鼻腔，充分休息。|细菌性者需抗生素，疗程需足；避免长期使用减充血剂。
pulmonary_embolism|肺栓塞|I26|急诊科|1|tertiary|0.006|dyspnea:.9;chest_pain:.6;hemoptysis:.2;swelling_limb:.35;syncope:.2;palpitation:.4|adult|D-二聚体、CT肺动脉造影|血栓阻塞肺动脉，起病急，呼吸困难、胸痛，可危及生命。|长期卧床、手术后注意下肢活动；一旦出现突发呼吸困难立即呼叫 120。|抗凝治疗需在医院启动，居家期间严格遵医嘱，监测出血。
pneumothorax|气胸|J93|胸外科|2|tertiary|0.004|chest_pain:.9;dyspnea:.9;cough:.3|adult|胸部X线/CT|胸膜腔内积气，突发一侧胸痛和呼吸困难，常见于瘦高体型青年。|立即就医，保持半卧位，避免剧烈运动。|由急诊医生评估是否需要胸腔闭式引流。
acute_mi|急性心肌梗死|I21|胸痛中心|1|tertiary|0.01|chest_pain:.95;sweat:.7;radiating_pain:.6;dyspnea:.5;nausea:.4;chest_pressure:.6;syncope:.15|adult|心电图、肌钙蛋白|冠状动脉急性闭塞导致心肌坏死，压榨性胸痛可向左肩臂放射，伴大汗，是急危重症。|立即拨打 120，保持安静、避免活动；不要自行驾车前往；有医嘱可嚼服阿司匹林。|阿司匹林仅在无禁忌时遵医嘱嚼服；硝酸甘油需遵医嘱，血压低时禁用。
angina|稳定型心绞痛|I20|心血管内科|3|secondary|0.03|chest_pain:.85;chest_pressure:.8;radiating_pain:.4;dyspnea:.3;sweat:.15|adult|心电图、运动试验、冠脉CTA|劳力或情绪激动时出现胸骨后压迫样疼痛，休息数分钟缓解。|控制血压血脂血糖，戒烟，规律运动；若疼痛加重或休息不缓解立即就医。|阿司匹林、他汀类需规律服用；舌下含服硝酸甘油时取坐位。
hypertension|高血压病|I10|高血压科|4|community|0.09|headache:.4;dizziness:.45;palpitation:.1;fatigue:.2;chest_pressure:.1|adult|血压监测、动态血压、肾功能|血压持续升高，早期多无症状，可有头晕头痛，长期可损伤心脑肾。|低盐饮食、减重、规律运动；家庭自测血压并记录。|降压药需长期规律服用，不要自行增减或停药。
arrhythmia|心律失常|I49|心律失常科|3|secondary|0.03|palpitation:.95;chest_pressure:.3;dizziness:.35;syncope:.15;fatigue:.3;dyspnea:.2|any|心电图、动态心电图、心脏超声|心跳过快、过慢或不规则，表现为心慌、头晕，严重时晕厥。|避免咖啡、浓茶、熬夜；记录发作时的心率。|抗心律失常药物需在医生指导下使用，不可自行加减。
heart_failure|慢性心力衰竭|I50|心力衰竭科|3|tertiary|0.015|dyspnea:.85;orthopnea:.6;edema:.75;fatigue:.7;cough:.4;palpitation:.35|elder|BNP、心脏超声、胸片|心脏泵血功能下降，表现为活动后气短、夜间不能平卧、下肢水肿。|限盐限水，每日称体重；体重 3 日增长超过 2kg 就医。|利尿剂、ARNI/β 受体阻滞剂等需规律服用并随访。
aortic_dissection|主动脉夹层|I71|胸痛中心|1|tertiary|0.003|chest_pain:.95;back_pain:.5;sweat:.4;syncope:.2|adult|主动脉CTA|主动脉内膜撕裂，突发撕裂样胸背痛，死亡率高，需急诊处理。|立即呼叫 120，避免用力与情绪激动，控制血压。|切勿自行服用抗凝药物，以免加重出血。
stroke|脑卒中|I63|脑血管病科|1|tertiary|0.015|sudden_weakness:.85;speech_difficulty:.6;facial_droop:.6;dizziness:.5;headache:.3;limb_numb:.3;coma:.1|elder|头颅CT/MRI、血管评估|脑血管急性阻塞或破裂。口角歪斜、肢体无力、言语不清（FAST）是典型表现，溶栓时间窗仅数小时。|立即呼叫 120，记录发病时间；不要进食、不要自行服药；平卧并保持呼吸道通畅。|发病时间窗内的溶栓/取栓必须在卒中中心实施。
migraine|偏头痛|G43|头痛门诊|4|secondary|0.05|headache:.98;nausea:.6;vomiting:.35;dizziness:.2|any|头颅MRI(排除继发)|反复发作的搏动性头痛，常伴恶心、畏光畏声，多为一侧。|规律作息，记录诱因（睡眠不足、特定食物）；发作时安静避光休息。|急性期可用止痛药或曲坦类药物，避免药物过度使用性头痛。
tension_headache|紧张性头痛|G44|神经内科|4|community|0.05|headache:.95;insomnia:.25;neck_pain:.35;anxiety:.2;fatigue:.2|any|颈椎评估、头颅检查(必要时)|最常见的原发性头痛，双侧压迫样，与压力、肌肉紧张有关。|放松训练、热敷颈肩、改善睡眠。|止痛药不宜长期服用，每月不超过 10-15 天。
bppv|良性阵发性位置性眩晕|H81|听力与眩晕科|4|secondary|0.03|dizziness:.98;nausea:.5;vomiting:.3;tinnitus:.15|any|位置诱发试验|体位改变（起床、翻身）诱发的短暂旋转性眩晕，可通过手法复位治疗。|起身动作放缓，避免突然转头；复位后短期避免剧烈体位变化。|前庭抑制药只短期使用，长期使用会影响代偿。
epilepsy|癫痫|G40|癫痫科|2|tertiary|0.008|convulsion:.9;coma:.6;syncope:.3|any|脑电图、头颅MRI|脑神经元异常放电导致的反复发作，表现为抽搐、意识丧失。|发作时让患者侧卧、移开危险物、勿塞物入口，记录时长；超过 5 分钟拨打 120。|抗癫痫药需规律服用，不能擅自停药。
parkinson|帕金森病|G20|帕金森与运动障碍科|3|tertiary|0.006|tremor:.85;stiffness:.85;memory_loss:.1|elder|神经系统查体、多巴胺能药物反应|进行性神经变性疾病，静止性震颤、肌肉僵硬、动作迟缓。|康复训练、防跌倒、家庭环境适老化改造。|左旋多巴类药物需按时按量服用，避免突然停药。
alzheimer|阿尔茨海默病|G30|神经内科|3|tertiary|0.006|memory_loss:.95;low_mood:.3;insomnia:.2;anxiety:.15|elder|认知量表、头颅MRI|以记忆力减退、认知功能下降为特征的神经退行性疾病。|多参与社交与脑力活动，保持规律作息，防走失。|胆碱酯酶抑制剂等需由医生评估后长期使用。
sah|蛛网膜下腔出血|I60|神经外科|1|tertiary|0.003|thunderclap:.95;headache:.95;vomiting:.6;coma:.25;nausea:.5|adult|头颅CT、CTA|突发“一生中最剧烈”的爆炸样头痛，常伴呕吐、颈项强直，危及生命。|立即呼叫 120，平卧安静，避免用力。|不要自行服用抗凝或抗血小板药。
gastritis|急慢性胃炎|K29|消化内科|4|community|0.09|epigastric_pain:.85;bloating:.6;nausea:.45;acid_reflux:.4;appetite_loss:.4;vomiting:.2|any|幽门螺杆菌检测、胃镜|胃黏膜炎症，上腹痛、饱胀、恶心，与饮食不规律、幽门螺杆菌感染相关。|规律进餐、少食辛辣刺激，避免饮酒；必要时幽门螺杆菌根除。|抑酸、保护胃黏膜药物遵医嘱；避免长期自行服用非甾体止痛药。
peptic_ulcer|消化性溃疡|K27|消化内科|3|secondary|0.03|epigastric_pain:.9;acid_reflux:.5;bloating:.3;bloody_stool:.12;nausea:.3|any|胃镜、幽门螺杆菌检测|胃或十二指肠黏膜缺损，节律性上腹痛，可并发出血穿孔。|戒烟限酒；出现黑便、呕血应立即就医。|质子泵抑制剂需足疗程；根除幽门螺杆菌可预防复发。
gerd|胃食管反流病|K21|消化内科|4|community|0.04|acid_reflux:.95;chest_pain:.25;dysphagia:.15;cough:.2;bloating:.3|any|胃镜、24小时食管pH监测|胃内容物反流入食管，反酸烧心，可伴胸骨后疼痛、慢性咳嗽。|少食多餐、睡前 3 小时勿进食、抬高床头；控制体重。|抑酸药需遵医嘱规律服用，症状缓解后逐步减量。
gastroenteritis|急性胃肠炎|A09|消化内科|3|community|0.08|diarrhea:.95;vomiting:.7;abd_pain:.75;nausea:.7;fever:.3|any|血常规、便常规|多由感染或食物不洁引起，腹泻、呕吐、腹痛，严重可脱水。|口服补液盐，少量多次饮水；注意饮食卫生；出现尿少、精神差需就医。|止泻药在感染性腹泻中需谨慎；抗生素需遵医嘱。
ibs|肠易激综合征|K58|消化内科|4|community|0.03|abd_pain:.8;diarrhea:.5;constipation:.4;bloating:.7|any|便常规、肠镜(排除器质性病变)|功能性肠病，反复腹痛、腹胀伴排便习惯改变，与情绪压力相关。|记录饮食日记，避免诱发食物；缓解压力，规律运动。|解痉药、益生菌遵医嘱；报警症状（便血、消瘦）需完善检查。
appendicitis|急性阑尾炎|K35|普通外科|2|secondary|0.02|rlq_pain:.9;abd_pain:.6;nausea:.6;vomiting:.4;fever:.5;appetite_loss:.6|any|血常规、腹部超声/CT|典型为转移性右下腹痛，伴发热恶心，可穿孔，需尽早手术评估。|禁食禁水，不要自行服用止痛药掩盖病情，尽快就医。|不要自行使用止痛药或泻药。
cholecystitis|胆囊炎/胆石症|K80|肝胆外科|3|secondary|0.025|ruq_pain:.9;nausea:.55;vomiting:.4;fever:.35;jaundice:.2;bloating:.3|any|腹部超声、肝功能|油腻饮食后右上腹疼痛，可伴发热、黄疸。|低脂饮食，规律进餐；反复发作可考虑手术切除胆囊。|止痛药物应在诊断明确后使用。
pancreatitis|急性胰腺炎|K85|消化内科|2|tertiary|0.01|epigastric_pain:.95;vomiting:.7;nausea:.7;fever:.3;abd_pain:.5;bloating:.4|any|血/尿淀粉酶、脂肪酶、腹部CT|暴饮暴食、胆石或饮酒诱发，上腹持续剧痛向腰背放射，需住院治疗。|禁食，及时就医；戒酒，控制血脂。|需在医院内补液及对症治疗，不要自行服药。
gi_bleeding|消化道出血|K92|消化内科|2|tertiary|0.01|hematemesis:.6;bloody_stool:.7;syncope:.2;pallor:.4;epigastric_pain:.3|any|血常规、粪便潜血、急诊胃镜|表现为呕血、黑便，严重者出现头晕、晕厥等失血表现。|禁食水、侧卧防止误吸，立即就医。|避免自行服用阿司匹林等损伤胃黏膜药物。
bowel_obstruction|肠梗阻|K56|普通外科|2|tertiary|0.006|abd_pain:.95;vomiting:.8;bloating:.85;constipation:.7|any|腹部立位平片、腹部CT|腹痛、呕吐、腹胀、停止排气排便，需急诊评估。|禁食禁水，尽快就诊。|不要自行服用泻药。
hepatitis|病毒性肝炎|B15|感染科|3|secondary|0.015|jaundice:.6;fatigue:.8;appetite_loss:.8;nausea:.6;ruq_pain:.3;fever:.2|any|肝功能、肝炎病毒标志物|肝炎病毒引起肝脏炎症，乏力、纳差、黄疸，部分可慢性化。|接种乙肝疫苗；注意饮食卫生；避免饮酒。|抗病毒治疗需在专科医生指导下长期进行。
functional_constipation|功能性便秘|K59|消化内科|4|community|0.04|constipation:.98;bloating:.4;abd_pain:.25|any|肠镜(报警症状时)|排便次数减少、粪便干硬，多与饮食、运动不足相关。|增加膳食纤维和饮水，规律排便；适度运动。|避免长期依赖刺激性泻药。
hemorrhoids|痔疮|K64|肛肠外科|4|community|0.05|anal_bleed:.85;anal_pain:.85;constipation:.3|any|肛门指诊、肛门镜|肛垫病理性肥大，便后滴血、肛门肿物脱出或疼痛。|保持大便通畅，温水坐浴，避免久坐久蹲；便血持续应排除肠道肿瘤。|外用栓剂和软膏遵医嘱；便血量大或持续需检查。
ibd|炎症性肠病|K50|炎症性肠病科|3|tertiary|0.008|diarrhea:.85;bloody_stool:.6;abd_pain:.75;weight_loss:.4;fever:.25|any|肠镜、粪钙卫蛋白|慢性反复发作的肠道炎症，腹泻、腹痛、黏液脓血便。|营养支持、避免诱发食物，长期随访。|免疫抑制/生物制剂需定期监测，勿擅自停药。
inguinal_hernia|腹股沟疝|K40|疝与腹壁外科|4|secondary|0.01|hernia_lump:.98;abd_pain:.2|any|腹股沟超声|腹腔内容物经腹壁薄弱处突出，站立时出现肿块，平卧可回纳。|避免剧烈咳嗽、便秘与负重；肿块不能回纳伴剧痛需急诊。|手术是根治方法，药物无法治愈。
diabetes|糖尿病|E11|内分泌科|3|secondary|0.04|polydipsia:.9;weight_loss:.5;fatigue:.5;blurred_vision:.25;polyuria_thirst_child:.4|adult|空腹/餐后血糖、糖化血红蛋白|多饮、多尿、消瘦为典型表现，长期高血糖损害眼、肾、神经和心血管。|控制饮食、规律运动、监测血糖；定期查眼底和肾功能。|降糖药/胰岛素需按医嘱使用，警惕低血糖。
hyperthyroidism|甲状腺功能亢进症|E05|甲状腺病科|3|secondary|0.012|heat_intolerance:.8;palpitation:.7;weight_loss:.6;tremor:.6;thyroid_lump:.5;fatigue:.4;insomnia:.3|any|甲功五项、甲状腺超声|甲状腺激素分泌过多，怕热多汗、心慌、手抖、消瘦。|低碘饮食，避免情绪激动；定期复查甲功。|抗甲状腺药物需监测肝功及白细胞，不可自行停药。
thyroid_nodule|甲状腺结节|E04|甲状腺外科|4|secondary|0.02|thyroid_lump:.95;dysphagia:.1;hoarse:.1|any|甲状腺超声、细针穿刺|多数为良性，体检发现常见，需根据超声分级随访或穿刺。|定期超声复查；出现声嘶、吞咽困难、短期增大及时就诊。|无症状的良性结节一般无需药物治疗。
gout|痛风|M10|风湿免疫科|3|secondary|0.02|joint_pain:.95;fever:.15|M|血尿酸、关节超声|高尿酸血症导致关节急性红肿剧痛，常夜间发作，多见于男性第一跖趾关节。|低嘌呤饮食，限酒，多饮水；发作期抬高患肢。|急性期抗炎止痛药需遵医嘱；降尿酸药不宜在急性期自行启动。
depression|抑郁症|F32|心理科|3|specialty|0.04|low_mood:.95;insomnia:.7;fatigue:.6;appetite_loss:.5;anxiety:.4;suicidal:.2;memory_loss:.2|adult|PHQ-9/HAMD量表、甲功|持续情绪低落、兴趣丧失、睡眠食欲改变，是可治疗的疾病。|规律作息与运动，保持社交；有自杀念头时立即求助家人与专业机构。|抗抑郁药起效需 2-4 周，不可自行停药。
anxiety_disorder|焦虑障碍|F41|心理科|3|specialty|0.035|anxiety:.95;palpitation:.6;insomnia:.55;chest_pressure:.4;dizziness:.3;sweat:.3|adult|GAD-7量表、心电图(排除器质性)|过度担忧与紧张，可伴心慌、胸闷、出汗等躯体症状，惊恐发作时伴濒死感。|放松训练、规律运动，认知行为治疗有效。|苯二氮卓类药物有依赖风险，仅短期遵医嘱使用。
insomnia_disorder|失眠障碍|G47|睡眠医学科|4|secondary|0.04|insomnia:.99;fatigue:.4;anxiety:.3;headache:.15|any|睡眠日记、多导睡眠监测|入睡困难、睡眠维持困难或早醒，影响白天功能。|固定作息、睡前减少电子设备；认知行为治疗(CBT-I)为首选。|安眠药物短期遵医嘱使用，避免自行长期服用。
schizophrenia|精神分裂症|F20|精神科|3|specialty|0.006|hallucination:.9;insomnia:.4;anxiety:.3;low_mood:.2|adult|精神检查、量表|以幻觉、妄想、思维紊乱为特点的重性精神疾病，需专科规范治疗。|家属陪同就诊，保障安全，维持规律服药。|抗精神病药需长期规律服用并定期监测。
ocd|强迫症|F42|心理科|4|specialty|0.01|compulsion:.98;anxiety:.6|any|Y-BOCS量表|反复出现的强迫思维或行为，患者明知不合理但难以控制。|暴露与反应预防治疗(ERP)有效。|SSRI 类药物需足量足疗程。
adhd|注意缺陷多动障碍|F90|儿童精神科|4|specialty|0.01|attention_deficit:.98|child|行为量表、注意力测评|儿童常见的神经发育障碍，注意力不集中、多动冲动。|家校配合，行为训练，规律作息。|药物治疗需在专科医生评估后使用。
substance_dependence|成瘾与物质依赖|F10|成瘾医学科|3|specialty|0.005|addiction:.98;insomnia:.3;anxiety:.3|adult|依赖评估、毒物检测|酒精、药物等物质依赖，戒断期可出现严重症状，需医疗监督。|主动求助，不要突然独自戒断。|戒断治疗必须在医生指导下进行。
tobacco_dependence|烟草依赖|F17|戒烟门诊|4|community|0.005|smoking:.98|adult|呼出气一氧化碳检测|尼古丁依赖，是多种癌症和心肺疾病的危险因素。|设定戒烟日，寻求家人和专业戒烟门诊支持。|尼古丁替代、伐尼克兰等需遵医嘱。
lumbar_disc|腰椎间盘突出症|M51|脊柱外科|4|secondary|0.045|back_pain:.9;leg_numb:.8;limb_numb:.1|any|腰椎MRI、CT|椎间盘突出压迫神经，腰痛伴一侧下肢放射痛麻木。|卧硬板床休息，避免弯腰负重，核心肌群锻炼。|非甾体药物、神经营养药遵医嘱；出现大小便障碍需急诊。
cervical_spondylosis|颈椎病|M47|骨科|4|secondary|0.05|neck_pain:.95;limb_numb:.55;dizziness:.35;headache:.25|any|颈椎X线、MRI|颈椎退变压迫神经或血管，颈肩痛、手麻、头晕。|避免长期低头，加强颈部肌肉锻炼，调整枕头高度。|短期使用消炎镇痛药，勿盲目暴力推拿。
knee_oa|骨关节炎|M17|关节外科|4|secondary|0.04|joint_pain:.95;morning_stiff:.15|elder|关节X线、MRI|关节软骨退变，活动后关节痛，晨僵一般短于 30 分钟。|控制体重，避免爬山爬楼，股四头肌锻炼。|外用及口服非甾体药需注意胃肠与肾脏风险。
rheumatoid_arthritis|类风湿关节炎|M06|风湿免疫科|3|tertiary|0.015|joint_pain:.9;morning_stiff:.85;fatigue:.4;fever:.2|FA|类风湿因子、抗CCP、血沉|对称性小关节炎症，晨僵超过 1 小时，需早期规范治疗防止关节破坏。|关节保暖及功能锻炼，长期随访。|DMARDs 起效慢，需定期监测血常规和肝肾功能。
fracture|骨折|S72|创伤骨科|3|secondary|0.03|trauma:.9;fracture_sign:.85;joint_pain:.3|any|X线、CT|外伤后局部畸形、肿胀、异常活动及功能障碍，应固定后尽快就医。|就地固定伤肢，避免搬动，开放伤口先止血包扎。|不要自行复位，止痛药在诊断明确后使用。
soft_tissue_injury|软组织扭挫伤|S93|骨科|4|community|0.06|trauma:.95;joint_pain:.55|any|X线(排除骨折)|关节韧带扭伤或软组织挫伤，早期 RICE 处理（休息、冰敷、加压、抬高）。|48 小时内冷敷，之后热敷；肿痛加重或不能负重需拍片。|外用消炎镇痛药，避免过早剧烈活动。
plantar_fasciitis|足底筋膜炎|M72|骨科|4|secondary|0.015|heel_pain:.98|any|足部超声|晨起第一步足跟痛为特点，与过度负重、扁平足相关。|穿缓冲性好的鞋，牵拉小腿和足底筋膜。|局部封闭或药物遵医嘱。
dvt|下肢深静脉血栓|I80|血管外科|2|tertiary|0.008|swelling_limb:.95;joint_pain:.1;edema:.3|adult|下肢静脉超声、D-二聚体|单侧下肢肿胀疼痛，血栓脱落可致肺栓塞，需尽快就医。|避免按摩患肢，卧床抬高，尽快就诊。|抗凝治疗需遵医嘱，监测出血。
varicose_veins|下肢静脉曲张|I83|血管外科|4|secondary|0.02|varicose:.98;edema:.3|any|下肢静脉超声|下肢浅静脉迂曲扩张，久站后沉重酸胀。|避免久站久坐，穿医用弹力袜，抬腿休息。|药物仅能缓解症状，严重者需手术或微创治疗。
pad|下肢动脉硬化闭塞症|I70|血管外科|3|tertiary|0.008|claudication:.95|elder|踝肱指数、下肢动脉CTA|行走一段距离后小腿痛、需休息才缓解（间歇性跛行），严重可发展为静息痛、坏疽。|戒烟，控制三高，步行锻炼。|抗血小板、他汀类药物需长期服用。
uti|尿路感染|N39|泌尿外科|4|community|0.07|dysuria:.98;hematuria:.2;pelvic_pain:.3;flank_pain:.1;fever:.15|any|尿常规、尿培养|细菌感染引起尿频、尿急、尿痛，女性多见，发热腰痛提示上尿路感染。|多饮水、不憋尿，注意会阴清洁。|抗生素需依据尿培养及医嘱，足疗程。
urolithiasis|泌尿系结石|N20|泌尿外科|3|secondary|0.03|flank_pain:.9;hematuria:.6;dysuria:.3;nausea:.3;vomiting:.25|any|泌尿系超声、低剂量CT|腰腹部突发绞痛并向下腹及会阴放射，可伴血尿。|每日饮水 2000-3000ml，适度跳跃运动；发热伴绞痛需急诊。|止痛、排石药遵医嘱，较大结石需碎石或手术。
bph|前列腺增生|N40|泌尿外科|4|secondary|0.03|urine_retention:.95;dysuria:.35|ME|前列腺超声、PSA|老年男性排尿困难、夜尿增多、尿线变细。|避免憋尿和饮酒，睡前少饮水。|α受体阻滞剂可能引起体位性低血压，需遵医嘱。
prostatitis|前列腺炎|N41|男科|4|community|0.025|dysuria:.6;pelvic_pain:.4;urine_retention:.3;erectile_dysfunction:.15|M|前列腺液常规、泌尿系超声|青壮年男性尿频、尿急、会阴及下腹不适。|规律生活，避免久坐饮酒，局部热水坐浴。|抗生素需依据培养结果，疗程较长。
erectile_dysfunction_d|勃起功能障碍|N52|男科|4|community|0.01|erectile_dysfunction:.99|M|血糖血脂、激素水平|与心血管、糖尿病、心理因素相关，可作为全身疾病的信号。|控制基础疾病，戒烟限酒，规律运动。|PDE5 抑制剂有禁忌证，需医生评估后使用。
testicular_torsion|睾丸扭转|N44|泌尿外科|2|tertiary|0.004|scrotal_pain:.95;nausea:.4;vomiting:.3|M|阴囊彩超|突发剧烈阴囊疼痛，6 小时内手术挽救率高，是泌尿外科急症。|立即前往急诊，禁食禁水。|不要自行服用止痛药延误就医。
epididymitis|附睾炎|N45|男科|4|community|0.01|scrotal_pain:.85;dysuria:.4;fever:.3|M|阴囊超声、尿常规|附睾感染引起阴囊坠痛肿胀，可伴发热、尿路症状。|托起阴囊、休息，禁欲；与睾丸扭转需鉴别。|抗生素需遵医嘱。
ckd|慢性肾脏病/肾炎|N18|肾内科|3|tertiary|0.012|edema:.8;hematuria:.4;fatigue:.5;appetite_loss:.3|adult|尿常规、肾功能、尿蛋白定量|眼睑及下肢水肿、血尿蛋白尿，早期可无症状，需定期筛查。|低盐优质蛋白饮食，控制血压血糖。|避免肾毒性药物，用药前告知肾病史。
stress_incontinence|压力性尿失禁|N39.3|盆底康复科|4|secondary|0.015|urine_incontinence:.98|F|盆底肌评估|咳嗽、打喷嚏、运动时不自主漏尿，与分娩、绝经有关。|盆底肌(凯格尔)训练，控制体重。|药物及手术方案需专科评估。
female_infertility|不孕不育症|N97|生殖医学科|4|specialty|0.02|infertility:.99;menstrual_irreg:.3|any|性激素、输卵管造影、精液分析|正常性生活未避孕 1 年未孕需夫妻双方检查。|调整生活方式，监测排卵。|促排卵药需在医生监测下使用。
vaginitis|阴道炎|N76|妇科|4|community|0.06|vag_discharge:.98;pelvic_pain:.15|F|白带常规、分泌物检查|阴道菌群失衡或感染，白带异常、外阴瘙痒。|穿棉质内裤，避免过度冲洗阴道；性伴侣同治(必要时)。|需依据病原体选择抗真菌/抗菌药，勿自行滥用。
menstrual_disorder|月经失调|N92|妇科内分泌科|4|secondary|0.05|menstrual_irreg:.95;vag_bleeding:.3|FA|性激素六项、妇科超声|月经周期、经期或经量异常，需排除妊娠及内分泌疾病。|规律作息，控制体重，记录月经周期。|激素类药物需遵医嘱使用。
primary_dysmenorrhea|痛经|N94|妇科|4|community|0.04|dysmenorrhea:.98;pelvic_pain:.3;nausea:.2|FA|妇科超声|经期下腹痉挛性疼痛，部分与子宫内膜异位症相关。|腹部保暖，规律运动；疼痛逐年加重需检查。|非甾体抗炎药可缓解，宜经前开始服用。
pelvic_inflammatory|盆腔炎|N73|妇科|3|secondary|0.02|pelvic_pain:.9;vag_discharge:.6;fever:.4;vag_bleeding:.2|FA|妇科检查、超声、白带检查|女性上生殖道感染，下腹痛、白带增多伴发热。|及时规范治疗防止不孕，性伴侣同治。|抗生素足疗程，不自行停药。
uterine_fibroid|子宫肌瘤|D25|妇科|4|secondary|0.025|vag_bleeding:.6;menstrual_irreg:.5;pelvic_pain:.4|FA|妇科超声|女性常见良性肿瘤，经量增多、经期延长、下腹坠胀。|定期随访；贫血者及时治疗。|药物及手术方案需妇科评估。
cervical_lesion|宫颈病变|N87|妇科|3|secondary|0.015|vag_bleeding:.6;vag_discharge:.5|FA|TCT、HPV检测、阴道镜|同房后出血、白带异常需排查宫颈病变，定期宫颈癌筛查可早期发现。|接种 HPV 疫苗，定期筛查。|治疗方案依据病理结果确定。
ectopic_pregnancy|异位妊娠|O00|妇科|2|tertiary|0.004|amenorrhea:.9;pelvic_pain:.85;vag_bleeding:.7;abd_pain:.6;syncope:.25|FA|血HCG、妇科超声|受精卵着床于子宫外，停经后下腹痛与阴道出血，破裂可致休克，需急诊处理。|立即急诊就医，禁食禁水。|不要自行服用止痛药。
early_pregnancy|早孕|Z32|产科|4|secondary|0.05|amenorrhea:.95;nausea:.6;vomiting:.3;fatigue:.3|FA|血HCG、早孕超声|停经、恶心、乏力，需确认宫内妊娠并开始孕期保健。|补充叶酸，避免烟酒，不要自行服药。|孕期用药必须告知医生。
prenatal_checkup|产前检查|Z34|产科|4|secondary|0.05|prenatal:.98;amenorrhea:.3|FA|产前超声、唐筛、OGTT等|按孕周进行规范产检，筛查胎儿异常及妊娠并发症。|按时产检，记录胎动。|孕期用药遵医嘱。
labor|临产/分娩|O80|产科|2|tertiary|0.01|labor_signs:.98;abd_pain:.5;vag_bleeding:.3|FA|产科检查、胎心监护|规律宫缩、见红或破水提示临产，应前往有产科条件的医院。|携带产检资料，破水后平卧入院。|在产科医生指导下处理。
menopause_syndrome|更年期综合征|N95|妇科内分泌科|4|secondary|0.02|hot_flash:.95;insomnia:.5;menstrual_irreg:.5;anxiety:.3;low_mood:.3;palpitation:.2|FE|性激素、骨密度|绝经前后出现潮热、失眠、情绪波动，可进行生活方式和激素治疗评估。|规律运动，补钙，保持心态平和。|激素治疗有适应症与禁忌症，需医生评估。
breast_hyperplasia|乳腺增生|N60|乳腺外科|4|secondary|0.04|breast_pain:.9;breast_lump:.5|FA|乳腺超声、钼靶|与激素波动相关，经前乳房胀痛，月经后缓解。|穿舒适内衣，避免咖啡因，定期乳腺检查。|通常无需药物，症状明显遵医嘱。
breast_cancer|乳腺癌|C50|乳腺外科|3|specialty|0.01|breast_lump:.9;nipple_discharge:.3;lymph_node:.2|F|乳腺超声、钼靶、穿刺活检|乳房无痛性肿块、乳头血性溢液等需尽快排查，早发现治愈率高。|定期乳腺自检和筛查。|治疗方案依据病理分型确定。
hfmd|手足口病|B08|儿科|3|secondary|0.02|fever:.8;rash:.9;mouth_ulcer:.8;poor_feeding:.4|child|咽拭子肠道病毒核酸|多见于 5 岁以下儿童，手足及口腔疱疹伴发热，少数重症。|隔离至疱疹结痂，勤洗手，高热嗜睡抽搐立即就医。|退热药遵医嘱，避免使用阿司匹林。
febrile_seizure|热性惊厥|R56|儿科|2|tertiary|0.006|fever:.9;convulsion:.95;coma:.3|child|血常规、脑电图|儿童发热时的抽搐发作，多数短暂自限，需排除颅内感染。|发作时侧卧、勿塞物入口、记录时长；超过 5 分钟立即 120。|不要自行喂药，待发作停止后就医。
pediatric_pneumonia|小儿肺炎|J18|小儿呼吸科|3|secondary|0.03|fever:.85;cough:.95;dyspnea:.5;sputum:.5|child|胸片、血常规|儿童发热咳嗽伴气促需警惕肺炎。|保持呼吸道通畅，多喝水，及时就医。|抗生素需遵医嘱，退热药按体重给药。
pediatric_diarrhea|小儿腹泻|A09|小儿消化科|3|secondary|0.04|diarrhea:.95;vomiting:.5;fever:.35;poor_feeding:.4|child|便常规、轮状病毒检测|儿童腹泻易脱水，首要补液，监测尿量与精神状态。|口服补液盐，继续喂养，注意手卫生。|益生菌、蒙脱石等遵医嘱使用，不盲目使用止泻药。
pediatric_urti|小儿上呼吸道感染|J06|儿科|4|community|0.08|fever:.7;cough:.6;runny_nose:.7;sore_throat:.4;nasal_congestion:.5|child|血常规(必要时)|儿童最常见的感染，发热、流涕、咳嗽，多数病毒感染自愈。|多饮水，退热对症；高热不退、精神差、气促需就医。|儿童退热药按体重和说明书使用，避免联合重复用药。
neonatal_jaundice_d|新生儿黄疸|P59|新生儿科|3|tertiary|0.02|neonatal_jaundice:.99;poor_feeding:.3|infant|经皮胆红素、血清胆红素|新生儿常见，生理性者可自行消退，过早出现或持续加重需就医。|勤喂养，适度日晒不能替代治疗；监测黄疸范围。|光疗需在医院进行。
infant_colic|婴儿肠绞痛/胀气|K59|儿童保健科|4|secondary|0.03|crying_infant:.9;flatulence_infant:.7;constipation:.2|infant|儿童保健评估|婴儿阵发性哭闹、胀气，多于数月内好转，需排除其他病因。|拍嗝、飞机抱、腹部按摩；母乳妈妈饮食调整。|益生菌等需在医生建议下使用。
growth_delay_d|生长发育迟缓|E34|小儿内分泌科|4|secondary|0.015|growth_delay:.99|child|骨龄、生长激素等|身高体重落后于同龄人需评估生长激素及营养状况。|均衡营养，充足睡眠，规律运动。|生长激素治疗需专科评估。
conjunctivitis|结膜炎|H10|眼科|4|community|0.05|eye_red:.95;eye_discharge:.7;eye_itch:.5;eye_pain:.2|any|裂隙灯检查|眼红、分泌物增多，细菌性和病毒性有传染性，需注意隔离。|勤洗手，不揉眼，毛巾单独使用。|滴眼液遵医嘱，不要自行使用含激素眼药水。
dry_eye|干眼症|H04|眼科|4|community|0.04|eye_dry:.95;eye_itch:.3;blurred_vision:.2|any|泪膜破裂时间、泪液分泌试验|长时间用眼、佩戴隐形眼镜等导致，眼干涩异物感。|用眼 20 分钟远眺 20 秒，多眨眼，使用加湿器。|人工泪液可按需使用，慎用含防腐剂制剂。
cataract|白内障|H25|白内障科|3|secondary|0.02|blurred_vision:.95|elder|裂隙灯、眼底检查|晶状体混浊导致无痛性视力渐进下降，手术是有效治疗方式。|防紫外线，控制糖尿病。|药物无法逆转混浊，视力影响生活时手术。
acute_glaucoma|急性闭角型青光眼|H40|青光眼科|2|tertiary|0.005|eye_pain:.9;headache:.7;nausea:.6;vomiting:.5;blurred_vision:.6;eye_red:.6|elder|眼压、前房角检查|眼痛、头痛、恶心呕吐伴视力骤降，易被误认为胃病，需急诊降眼压。|立即眼科急诊，避免暗处久留。|不要自行使用散瞳药物。
retinal_detachment|视网膜脱离|H33|眼底病科|2|tertiary|0.004|floaters:.8;sudden_vision_loss:.5;blurred_vision:.5|any|散瞳眼底检查|突然出现飞蚊增多、闪光感、视野缺损，需及时手术。|立即就医，减少头部活动。|药物无法复位。
refractive_error|屈光不正|H52|视光学科|4|community|0.05|blurred_vision:.9;eye_dry:.3;headache:.2|any|验光、眼轴检查|近视、远视、散光导致视物模糊，儿童青少年需定期监测。|控制近距离用眼，增加户外活动。|低浓度阿托品等需遵医嘱。
otitis_media|中耳炎|H66|耳科|4|secondary|0.03|ear_pain:.9;ear_discharge:.5;hearing_loss:.4;fever:.3|any|耳内镜、听力检查|儿童多见，耳痛耳闷、听力下降，鼓膜穿孔可流脓。|避免耳道进水，规范治疗上感。|滴耳液、抗生素遵医嘱，穿孔时慎用某些滴耳药。
sudden_deafness|突发性耳聋|H91|听力与眩晕科|3|secondary|0.02|hearing_loss:.95;tinnitus:.6;dizziness:.3|any|纯音测听|72 小时内突发听力下降，治疗窗口期短，需尽快就诊。|尽早就医，避免噪声。|激素等治疗需尽早开始。
tinnitus_d|耳鸣|H93|耳科|4|secondary|0.02|tinnitus:.98;hearing_loss:.3;insomnia:.2|any|听力检查|持续耳内嗡嗡声，可与噪声、压力、听力下降相关。|减少噪声暴露，改善睡眠，声治疗。|药物效果有限，需病因治疗。
epistaxis|鼻出血|R04|鼻科|4|community|0.02|nosebleed:.98|any|鼻内镜|多数为鼻中隔前部出血，可头前倾捏鼻翼压迫 10 分钟。|保持鼻腔湿润，勿挖鼻。|反复出血需排查凝血及血管问题。
laryngitis|喉炎/声带疾病|J04|咽喉科|4|secondary|0.02|hoarse:.95;sore_throat:.4;cough:.3|any|喉镜|声音嘶哑，持续超过 2-3 周需喉镜检查排除肿瘤。|禁声休息，避免吸烟及刺激性食物。|雾化吸入遵医嘱。
sleep_apnea|睡眠呼吸暂停|G47.3|睡眠医学科|4|secondary|0.015|snoring:.98;fatigue:.4;headache:.15|any|多导睡眠监测|打鼾伴夜间憋醒、白天嗜睡，增加高血压及心脑血管风险。|减重、侧卧睡，必要时使用呼吸机。|镇静催眠药可能加重病情。
foreign_body_ent|耳鼻咽喉异物|T17|耳鼻咽喉科|3|community|0.006|foreign_body:.98;sore_throat:.3;dysphagia:.2|any|内镜检查|鱼刺卡喉、小物件入鼻或耳，不要自行催吐或喝醋，应就医取出。|及时就医，勿用饭团、醋吞咽。|不要自行吞咽硬物。
pulpitis|牙髓炎|K04|牙体牙髓科|4|community|0.08|toothache:.95;dental_caries:.6|any|牙片、牙髓活力测试|冷热刺激痛、夜间自发痛，需根管治疗。|及时治疗，避免拖延；保持口腔清洁。|止痛药只能临时缓解。
caries|龋病|K02|牙体牙髓科|4|community|0.06|dental_caries:.95;toothache:.4|any|口腔检查、牙片|牙齿硬组织缺损，早期补牙即可，延误可发展为牙髓炎。|早晚刷牙，使用含氟牙膏，定期检查。|无特效药物，需补牙治疗。
periodontitis|牙周炎|K05|牙周科|4|community|0.05|gum_bleed:.85;gum_swelling:.75;tooth_loose:.5;toothache:.2|adult|牙周检查、牙片|牙龈出血红肿、牙周袋形成、牙齿松动，需洁治与牙周治疗。|巴氏刷牙法，使用牙线，每半年洁牙。|漱口水和抗生素仅作辅助。
pericoronitis|智齿冠周炎|K05.2|口腔颌面外科|4|community|0.03|wisdom_tooth:.9;jaw_pain:.5;toothache:.5;fever:.2|any|全景片|智齿萌出不全引起牙龈肿痛，可反复发作，必要时拔除。|冲洗盲袋，保持清洁。|急性期抗炎药遵医嘱。
aphthous_ulcer|复发性口腔溃疡|K12|口腔内科|4|community|0.04|mouth_ulcer:.98|any|口腔黏膜检查|口腔黏膜圆形溃疡，疼痛明显，多 7-14 天自愈，超过 2 周不愈需排查。|均衡饮食，避免尖硬食物，保证睡眠。|局部药膜漱口水可缓解症状。
orthodontic_need|牙列不齐/正畸|K07|口腔正畸科|4|secondary|0.02|malocclusion:.99|any|头颅侧位片、口扫|牙齿排列不齐或咬合异常，青少年和成人均可正畸。|定期复诊，清洁托槽周围。|无需药物。
tooth_loss|牙缺失|K08|口腔种植科|4|secondary|0.02|tooth_loose:.6|any|CBCT、牙片|牙缺失可通过种植、固定桥、活动义齿修复。|缺牙后及早修复，保持口腔卫生。|种植术后遵医嘱使用抗炎药。
tmj_disorder|颞下颌关节紊乱|K07.6|口腔颌面外科|4|secondary|0.015|jaw_pain:.95;headache:.2|any|颞下颌关节MRI|张口受限、弹响、关节区疼痛。|避免咀嚼硬物，不要大张口。|物理治疗和咬合板为常用方法。
urticaria|荨麻疹|L50|皮肤科|4|community|0.05|hives:.95;itch:.9;rash:.4|any|过敏原检测|皮肤风团，骤起骤消，剧烈瘙痒；伴喉头水肿或呼吸困难需急诊。|寻找并避免诱因，穿棉质衣物。|抗组胺药遵医嘱使用。
eczema_d|湿疹|L30|皮肤科|4|community|0.06|eczema:.9;itch:.9;rash:.6|any|皮肤检查|反复发作的瘙痒性炎症性皮肤病，保湿是基础。|避免热水烫洗、搔抓，涂抹保湿剂。|外用激素需遵医嘱，注意强度与疗程。
acne_d|痤疮|L70|皮肤科|4|community|0.05|acne:.99|any|皮肤检查|毛囊皮脂腺慢性炎症，青少年多见。|温和清洁，避免挤压，规律作息。|外用维 A 酸类、过氧化苯甲酰遵医嘱；异维 A 酸孕妇禁用。
tinea|癣|B35|皮肤科|4|community|0.04|fungal:.95;itch:.6|any|真菌镜检|真菌感染引起脚气、体癣等，需规范外用抗真菌药。|保持皮肤干燥，鞋袜消毒，避免共用毛巾。|足疗程使用抗真菌药，症状消失后继续用药。
herpes_zoster_d|带状疱疹|B02|皮肤科|3|secondary|0.02|herpes_zoster:.95;blister:.8;rash:.6;fever:.2|any|临床诊断、病毒检测|沿神经分布的簇状水疱伴剧痛，早期（72 小时内）抗病毒治疗可减少后遗神经痛。|保持疱疹清洁干燥，避免接触免疫低下者。|抗病毒药物需尽早使用，并遵医嘱止痛。
alopecia_d|脱发|L65|皮肤科|4|community|0.03|hair_loss:.99|any|毛发镜、激素水平|雄激素性脱发或斑秃等，需评估病因。|规律作息，减少压力。|米诺地尔、非那雄胺等需遵医嘱。
skin_tumor|皮肤肿物|D48|皮肤外科|3|secondary|0.015|skin_lesion:.98|any|皮肤镜、病理|痣短期变大、色素不均、易出血需警惕恶变。|避免摩擦刺激，防晒。|不要自行点痣或腐蚀。
wart_d|疣|B07|皮肤科|4|community|0.015|wart:.98|any|皮肤检查|人乳头瘤病毒感染，可通过冷冻等治疗。|避免搔抓，防止传播。|自行使用腐蚀剂可能留疤。
std_d|性传播疾病|A64|性病科|3|specialty|0.01|std_lesion:.95;dysuria:.3;vag_discharge:.2|adult|病原体检测|生殖器溃疡、疣体、尿道脓性分泌物需规范检查治疗，性伴同治。|安全性行为，规范治疗。|不要自行用药。
hiv_exposure|艾滋病暴露后评估|Z20.6|艾滋病门诊|2|specialty|0.004|hiv_risk:.98|any|HIV抗体/抗原检测|高危暴露后 72 小时内进行阻断评估效果最佳。|尽快前往疾控或艾滋病门诊。|暴露后预防(PEP)需遵医嘱足疗程。
contact_dermatitis|过敏性/接触性皮炎|L23|过敏性皮肤病科|4|community|0.03|rash:.85;itch:.85;blister:.2;allergic_swelling:.15|any|斑贴试验|接触过敏原后出现红斑、瘙痒，避免再接触是关键。|清洗接触部位，冷敷。|外用激素、抗组胺药遵医嘱。
lymphoma|淋巴瘤|C85|淋巴瘤科|3|specialty|0.004|lymph_node:.9;fever:.4;night_sweat:.5;weight_loss:.5;fatigue:.4|any|淋巴结活检、PET-CT|无痛性淋巴结肿大伴发热盗汗消瘦（B 症状）需尽早活检。|尽早到血液科/淋巴瘤科。|治疗方案依病理分型制定。
lung_cancer|肺癌|C34|胸部肿瘤科|3|specialty|0.008|cough:.8;hemoptysis:.45;weight_loss:.5;chest_pain:.35;dyspnea:.35|elder|低剂量胸部CT、病理|长期吸烟者持续咳嗽、痰中带血、消瘦需尽快胸部 CT。|戒烟，高危人群每年低剂量 CT 筛查。|治疗方案依病理与分期确定。
gastric_cancer|胃癌|C16|腹部肿瘤科|3|specialty|0.006|epigastric_pain:.7;weight_loss:.6;bloody_stool:.4;appetite_loss:.6;hematemesis:.15|adult|胃镜+活检|早期多无症状，持续上腹不适、消瘦、黑便需胃镜检查。|40 岁以上定期胃镜筛查，根除幽门螺杆菌。|方案依分期制定。
colorectal_cancer|结直肠癌|C18|肿瘤科|3|specialty|0.006|bloody_stool:.6;constipation:.4;diarrhea:.4;weight_loss:.5;abd_pain:.5;anal_bleed:.3|adult|肠镜+活检、肿瘤标志物|便血、排便习惯改变、消瘦需肠镜检查，早期治愈率高。|50 岁以上定期肠镜筛查。|治疗方案依分期制定。
anemia|贫血|D64|血液内科|3|secondary|0.025|pallor:.8;fatigue:.8;dizziness:.6;palpitation:.4;vag_bleeding:.15|any|血常规、铁代谢、网织红细胞|血红蛋白降低，乏力、头晕、面色苍白，需明确病因（缺铁、慢性失血等）。|均衡膳食，补充含铁食物；排查失血来源。|铁剂需遵医嘱，餐后服用减少胃肠反应。
hematologic_malignancy|血液系统疾病(白血病等)|D69|血液内科|2|tertiary|0.003|fever:.6;pallor:.6;fatigue:.6;gum_bleed:.4;nosebleed:.3;lymph_node:.2|any|血常规、骨穿|不明原因发热、贫血、出血倾向需尽快血液科就诊。|尽早就诊，避免自行服药。|方案依分型制定。
anaphylaxis|过敏性休克|T78.2|急诊科|1|tertiary|0.004|allergic_swelling:.9;dyspnea:.8;rash:.6;syncope:.3;wheeze:.4|any|急诊评估|接触过敏原后喉头水肿、呼吸困难、血压下降，需立即肾上腺素救治。|立即呼叫 120，平卧抬高下肢，使用自备肾上腺素笔。|肾上腺素应由专业人员或按医嘱使用。
acute_poisoning|急性中毒|T65|急诊科|2|tertiary|0.004|poison:.98;vomiting:.5;coma:.2;abd_pain:.3|any|毒物检测|误服药物、农药或煤气中毒，应尽快脱离环境并携带毒物样本就医。|保留包装，不要盲目催吐，拨打 120/中毒救助热线。|解毒措施需专业人员实施。
burn_injury|烧烫伤|T30|烧伤整形科|3|secondary|0.02|burn:.98|any|创面评估|用流动冷水冲洗 15-30 分钟，勿涂牙膏酱油，面积大或深度深需急诊。|冷疗、保护创面，避免挤破水疱。|烧伤药膏遵医嘱使用。
wound_laceration|外伤伤口|T14|急诊外科|3|community|0.03|wound:.95;bleeding_heavy:.1|any|伤口评估|清洁伤口、止血包扎；深伤口、污染伤口需评估破伤风预防。|直接压迫止血，不要拔出刺入异物。|破伤风疫苗/免疫球蛋白由医生评估。
massive_hemorrhage|大出血|R58|急诊外科|1|tertiary|0.003|bleeding_heavy:.99;syncope:.3;pallor:.3|any|急诊评估|短时间大量出血可致休克，需加压止血并立即呼叫 120。|直接压迫伤口，抬高伤肢，勿松开压迫。|止血带仅在专业指导下使用。
animal_bite_d|动物咬伤|W54|急诊科|3|community|0.01|animal_bite:.99|any|伤口评估|立即用流动清水和肥皂水冲洗 15 分钟，尽快接种狂犬疫苗。|冲洗伤口后尽快就医。|狂犬疫苗及免疫球蛋白需规范接种。
head_injury|颅脑外伤|S06|神经外科|2|tertiary|0.008|trauma:.8;headache:.7;vomiting:.5;syncope:.3;coma:.2;dizziness:.4|any|头颅CT|头部外伤后头痛、呕吐、意识改变提示颅内损伤，需急诊 CT。|保持平卧，观察意识变化。|不要饮酒或自行服用镇静药。
muscle_strain|肌肉劳损|M62|康复医学科|4|community|0.04|muscle_pain:.8;back_pain:.4;neck_pain:.3|any|体格检查|长期姿势不良或过度劳累引起的肌肉酸痛，休息和康复训练为主。|规律锻炼，避免久坐，热敷。|口服药物短期使用。
health_checkup|健康体检|Z00|体检中心|4|community|0.03|checkup:.98|any|套餐体检|按年龄及风险因素选择体检项目，进行肿瘤和慢病筛查。|保持体检前空腹、清淡饮食。|如长期服药请提前咨询医生。
vaccination|疫苗接种|Z23|疫苗接种门诊|4|community|0.03|vaccine:.98|any|疫苗接种咨询|成人及儿童按免疫程序接种，接种后留观 30 分钟。|接种前告知过敏史和近期疾病。|发热急性期暂缓接种。
""".strip()

SOURCE_BY_CATEGORY = {
    "内科": "《内科学》(第9版，人民卫生出版社)；中华医学会相关专科指南",
    "外科": "《外科学》(第9版，人民卫生出版社)；中华医学会外科学分会指南",
    "妇产": "《妇产科学》(第9版，人民卫生出版社)；中华医学会妇产科学分会指南",
    "儿科": "《儿科学》(第9版，人民卫生出版社)；中华医学会儿科学分会指南",
    "眼科": "《眼科学》(第9版，人民卫生出版社)",
    "耳鼻咽喉": "《耳鼻咽喉头颈外科学》(第9版，人民卫生出版社)",
    "口腔": "《口腔内科学》/《口腔颌面外科学》(人民卫生出版社)",
    "皮肤": "《皮肤性病学》(第9版，人民卫生出版社)",
    "精神心理": "《精神病学》(第8版，人民卫生出版社)；中华医学会精神医学分会指南",
    "中医": "《中医内科学》(人民卫生出版社)",
    "肿瘤": "《肿瘤学》/CSCO 诊疗指南",
    "急诊": "《急诊医学》(第3版，人民卫生出版社)；急诊病人病情分级指导原则",
    "心血管专科": "《内科学》(第9版)；中国心血管病相关指南",
    "神经专科": "《神经病学》(第8版，人民卫生出版社)；中国卒中指南",
    "内科亚专科": "《内科学》(第9版，人民卫生出版社)；中华医学会相关指南",
    "医技其他": "国家卫生健康委员会相关规范",
}

DISEASES: dict[str, dict] = {}
for _line in _RAW.splitlines():
    f = _line.split("|")
    assert len(f) == 13, (len(f), f[0])
    syms: dict[str, float] = {}
    for kv in f[7].split(";"):
        k, v = kv.split(":")
        syms[k] = float(v)
    DISEASES[f[0]] = {
        "id": f[0],
        "name": f[1],
        "icd10": f[2],
        "dept": f[3],
        "level": int(f[4]),
        "tier": f[5],
        "prior": float(f[6]),
        "symptoms": syms,
        "demo": f[8],
        "exams": [e.strip() for e in f[9].replace("、", ",").split(",") if e.strip()],
        "overview": f[10],
        "care": f[11],
        "medication": f[12],
    }
