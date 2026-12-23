"""症状知识库：标准症状 + 中文口语同义词 + 人体部位映射。

DSL: id|标准名|部位(逗号分隔)|同义词(逗号分隔)
部位: head eye ent mouth neck chest abdomen back_waist pelvis upper_limb lower_limb skin whole mind
"""
from __future__ import annotations

_RAW = """
fever|发热|whole|发烧,发热,体温高,高烧,低烧,发高烧,烧到,体温升高,烧了
chills|寒战|whole|寒战,打寒颤,怕冷发抖,发冷,畏寒发抖
fatigue|乏力|whole|乏力,没力气,疲劳,浑身无力,疲倦,没精神,全身无力,疲乏
weight_loss|体重下降|whole|消瘦,体重下降,变瘦,体重减轻,体重明显下降
night_sweat|盗汗|whole|盗汗,夜间出汗,晚上出汗,夜里出汗
sweat|大汗淋漓|whole|大汗淋漓,出冷汗,大汗,冒冷汗,冷汗直冒
edema|水肿|whole,lower_limb|水肿,浮肿,眼睑浮肿,下肢水肿,双腿肿
polydipsia|多饮多尿|whole|口渴多饮,多饮,多尿,尿多,口干多饮,三多一少
appetite_loss|食欲减退|whole,abdomen|食欲不振,没胃口,不想吃饭,食欲下降,食欲减退,吃不下饭
syncope|晕厥|whole,head|晕倒,昏厥,晕厥,昏倒,突然晕过去,眼前一黑晕倒
convulsion|抽搐|whole,head|抽搐,抽筋,惊厥,抽风,四肢抽动
coma|意识不清|whole,head|意识不清,昏迷,神志不清,叫不醒,意识丧失,意识模糊
pallor|面色苍白|whole,head|面色苍白,脸色苍白,贫血貌,脸色发白
heat_intolerance|怕热多汗|whole|怕热,多汗,易出汗,怕热多汗
lymph_node|淋巴结肿大|neck,whole|淋巴结肿大,颈部包块,脖子上有包,无痛性包块,淋巴结肿,摸到淋巴结
snoring|打鼾|ent,whole|打鼾,睡觉憋气,呼吸暂停,打呼噜,夜间憋醒打鼾
poison|中毒|whole|中毒,误服药物,吃错药,喝了农药,煤气中毒,误食
animal_bite|动物咬伤|skin,upper_limb,lower_limb|被狗咬,猫抓伤,蛇咬伤,咬伤,被动物咬,被猫抓,打狂犬疫苗,狂犬疫苗
hiv_risk|高危暴露|whole,pelvis|高危性行为,艾滋,hiv暴露,不洁性行为,针刺暴露
foreign_body|异物|ent,eye,neck|吞了异物,误吞,异物卡喉,鼻腔异物,眼睛进异物,异物入耳,卡了鱼刺,鱼刺卡
headache|头痛|head|头痛,头疼,脑袋疼,偏头痛,头部胀痛,头胀痛,太阳穴疼
thunderclap|突发剧烈头痛|head|突发剧烈头痛,爆炸样头痛,一生中最剧烈的头痛,雷击样头痛,突然头痛欲裂
dizziness|头晕|head|头晕,头昏,眩晕,天旋地转,头重脚轻,晕乎乎
sudden_weakness|单侧肢体无力|head,upper_limb,lower_limb|半身不遂,一侧肢体无力,一边手脚没力,偏瘫,单侧肢体无力,一侧手脚无力,半边身体没力气
speech_difficulty|言语不清|head|说话不清,口齿不清,言语含糊,说不出话,失语,言语不清,舌头不灵
facial_droop|口角歪斜|head|口角歪斜,嘴歪,面瘫,脸歪,嘴角歪,面部不对称
tinnitus|耳鸣|ent|耳鸣,耳朵嗡嗡响,耳朵里有声音
hearing_loss|听力下降|ent|耳聋,听不清,听力下降,听力减退,听不见
ear_pain|耳痛|ent|耳痛,耳朵疼,耳朵痛,耳道疼
ear_discharge|耳流脓|ent|耳朵流脓,耳漏,耳道流水,耳流脓
nasal_congestion|鼻塞|ent|鼻塞,鼻子不通气,鼻子堵,鼻子不透气
runny_nose|流涕|ent|流鼻涕,流清涕,鼻涕多,流涕,清鼻涕,脓鼻涕
sneeze|打喷嚏|ent|打喷嚏,喷嚏,连续喷嚏
nosebleed|鼻出血|ent|流鼻血,鼻出血,鼻衄,鼻子出血
sore_throat|咽痛|ent|嗓子疼,喉咙痛,咽喉痛,咽痛,喉咙疼,嗓子痛,咽喉肿痛,扁桃体肿大
hoarse|声音嘶哑|ent|声音嘶哑,嗓子哑,失声,声嘶,说话沙哑
dysphagia|吞咽困难|ent,neck,chest|吞咽困难,咽东西卡,吃东西咽不下,吞咽疼痛,吞咽不顺
eye_pain|眼痛|eye|眼痛,眼睛疼,眼睛痛,眼胀痛,眼球疼
eye_red|红眼|eye|眼红,红眼,眼睛红,结膜充血,眼白发红
blurred_vision|视物模糊|eye|视力模糊,看不清,视力下降,视物模糊,看东西模糊,近视加深,看东西重影
sudden_vision_loss|突然视力丧失|eye|突然看不见,突然失明,一眼黑矇,突然视力丧失,眼前突然一片黑
eye_itch|眼痒|eye|眼痒,眼睛痒,眼睛发痒
eye_discharge|眼分泌物多|eye|眼屎多,眼睛流脓,眼分泌物多,眼睛有脓性分泌物,眼睛流泪,迎风流泪
floaters|飞蚊症|eye|飞蚊,眼前黑影,眼前漂浮物,眼前有黑点,眼前闪光
toothache|牙痛|mouth|牙痛,牙疼,牙齿疼,牙齿痛,冷热刺激牙疼,咬东西牙疼
gum_bleed|牙龈出血|mouth|牙龈出血,刷牙出血,牙龈流血,刷牙流血
gum_swelling|牙龈肿痛|mouth|牙龈肿痛,牙龈肿,牙龈红肿,牙龈萎缩,牙周溢脓
mouth_ulcer|口腔溃疡|mouth|口腔溃疡,口疮,嘴里溃疡,口腔黏膜溃疡,嘴里长泡
wisdom_tooth|智齿冠周炎|mouth|智齿疼,智齿发炎,智齿肿痛,智齿
dental_caries|牙洞|mouth|蛀牙,牙洞,牙齿缺损,牙齿发黑,补牙,牙齿变黑
tooth_loose|牙齿松动|mouth|牙齿松动,牙松,牙齿脱落,缺牙,掉牙,镶牙
malocclusion|牙列不齐|mouth|牙齿不齐,牙列不齐,龅牙,地包天,牙齿矫正,想矫正牙齿
jaw_pain|张口受限|mouth|张口困难,下巴疼,颌面肿痛,张嘴疼,颞下颌关节弹响,面部肿胀
chest_pain|胸痛|chest|胸痛,胸口疼,胸闷痛,心口疼,胸口痛,胸前疼,胸骨后疼,胸骨后疼痛,压榨性胸痛,压榨样胸痛,胸骨后压榨,心前区疼痛
chest_pressure|胸闷|chest|胸闷,胸口发闷,憋闷,胸口压迫,胸部压迫感,胸口像压了石头,胸口堵
palpitation|心悸|chest|心慌,心悸,心跳快,心跳不规律,心跳加速,心跳漏拍,心率快
dyspnea|呼吸困难|chest|喘不过气,呼吸困难,气短,气促,憋气,喘气,呼吸费力,上气不接下气,呼吸急促
cough|咳嗽|chest,ent|咳嗽,干咳,咳了,阵发性咳嗽,持续咳嗽,咳个不停
sputum|咳痰|chest|有痰,咳痰,黄痰,白痰,痰多,咳黄痰,咳白痰,脓痰,咳出痰
hemoptysis|咯血|chest|咯血,咳血,痰中带血,咳出血
wheeze|喘息|chest|喘息,哮鸣,喘鸣,喘,胸部哮鸣音,喘憋,喘息发作
radiating_pain|向肩臂放射痛|chest,upper_limb,neck|向左肩放射,放射到左臂,左肩疼,放射至肩背,向肩部放射,向左臂放射,放射到下颌,疼痛放射,向左肩背放射
orthopnea|夜间不能平卧|chest|不能平卧,夜间憋醒,躺下喘,夜间阵发性呼吸困难,平躺憋气
breast_lump|乳房肿块|chest|乳房肿块,乳房有包,乳腺结节,乳房硬块,乳房包块,乳房摸到肿块
breast_pain|乳房胀痛|chest|乳房胀痛,乳房疼,乳腺疼,乳房痛,乳头疼
nipple_discharge|乳头溢液|chest|乳头溢液,乳头出水,乳头流液,乳头溢血
epigastric_pain|上腹痛|abdomen|胃痛,胃疼,上腹痛,心窝疼,胃部疼痛,上腹部疼痛,胃部不适,上腹疼,胃脘痛
abd_pain|腹痛|abdomen|腹痛,肚子疼,肚子痛,腹部疼痛,肚疼,肚子绞痛,阵发性腹痛,腹部绞痛
rlq_pain|右下腹痛|abdomen|右下腹痛,右下腹疼,转移性右下腹痛,右下腹部疼痛,肚脐周围痛后转右下腹
ruq_pain|右上腹痛|abdomen|右上腹痛,右上腹疼,右肋下痛,右上腹部疼痛,右上腹绞痛,油腻后右上腹痛
nausea|恶心|abdomen|恶心,想吐,反胃,泛恶,恶心想吐
vomiting|呕吐|abdomen|呕吐,吐了,呕了,喷射性呕吐,反复呕吐,一直吐
diarrhea|腹泻|abdomen|腹泻,拉肚子,拉稀,大便稀,水样便,稀便,大便次数增多,一天拉好几次
constipation|便秘|abdomen|便秘,大便干,排便困难,大便不通,几天没排便,大便干结
bloody_stool|黑便便血|abdomen|便血,大便带血,黑便,柏油样便,大便发黑,大便出血,脓血便,黏液脓血便
acid_reflux|反酸烧心|abdomen,chest|反酸,烧心,胃灼热,泛酸,吐酸水,胸骨后烧灼感
bloating|腹胀|abdomen|腹胀,肚子胀,胀气,胃胀,饱胀,饭后胀,嗳气
jaundice|黄疸|abdomen,skin,eye|皮肤发黄,眼睛发黄,黄疸,身目黄染,尿黄皮肤黄,巩膜黄染
hematemesis|呕血|abdomen|呕血,吐血,吐咖啡色,吐出咖啡渣样物,吐鲜血
rigid_abdomen|腹肌紧张|abdomen|肚子硬如板,腹部板状硬,全腹压痛,腹部硬,腹部压痛反跳痛,压痛反跳痛
anal_pain|肛门疼痛|abdomen,pelvis|肛门疼,肛门痛,痔疮,肛门肿物,肛门坠胀,肛门瘙痒,肛门有肿物脱出,肛裂
anal_bleed|便后出血|abdomen,pelvis|便后滴血,手纸带血,便后出血,排便时鲜血,大便时滴血,排便带鲜血
hernia_lump|腹股沟肿块|abdomen,pelvis|腹股沟肿块,疝气,小肠气,腹股沟鼓包,站立时肿块,腹股沟有包
dysuria|尿频尿急尿痛|pelvis|尿频,尿急,尿痛,小便疼,排尿灼痛,小便频繁,尿道刺痛,小便刺痛,小便灼热
hematuria|血尿|pelvis|血尿,尿血,小便带血,尿红,尿液发红,洗肉水样尿
flank_pain|腰腹绞痛|back_waist,pelvis|腰部绞痛,侧腰疼痛,肾区疼,肾绞痛,腰腹部绞痛放射至下腹,侧腹绞痛,腰痛放射至腹股沟
urine_retention|排尿困难|pelvis|排尿困难,尿不出,尿线细,尿等待,夜尿增多,尿不尽,尿滴沥,夜尿多
urine_incontinence|尿失禁|pelvis|尿失禁,漏尿,咳嗽漏尿,憋不住尿,打喷嚏漏尿
vag_bleeding|阴道出血|pelvis|阴道出血,阴道流血,不规则出血,经量多,异常子宫出血,同房后出血,绝经后出血,经期延长
menstrual_irreg|月经不调|pelvis|月经不调,月经紊乱,月经不规律,闭经,月经推迟,月经量少,月经提前
dysmenorrhea|痛经|pelvis,abdomen|痛经,经期腹痛,来月经肚子疼,经期疼痛
vag_discharge|白带异常|pelvis|白带异常,白带多,白带发黄,阴道分泌物,外阴瘙痒,白带有异味,豆腐渣样白带,阴道瘙痒
pelvic_pain|下腹痛|pelvis,abdomen|下腹痛,小腹痛,小腹疼,下腹坠痛,盆腔痛,下腹部疼痛,小腹坠痛,小肚子疼
amenorrhea|停经|pelvis|停经,月经没来,怀孕了,孕早期,验孕阳性,尿检怀孕,怀孕初期,怀孕,怀孕早期
labor_signs|临产征象|pelvis,abdomen|宫缩,见红,破水,孕晚期,胎动减少,待产,规律宫缩,羊水破了,孕足月
prenatal|孕期检查|pelvis,abdomen|孕检,产检,建档,孕期检查,唐筛,排畸,孕中期,怀孕建卡
scrotal_pain|阴囊疼痛|pelvis|阴囊疼,睾丸痛,睾丸肿痛,阴囊肿痛,阴囊疼痛,睾丸疼,睾丸坠痛
erectile_dysfunction|性功能障碍|pelvis|勃起困难,阳痿,性功能下降,早泄,勃起功能障碍,性欲减退
infertility|不孕不育|pelvis|不孕,备孕困难,怀不上,不育,婚后未孕,多年未孕,试管,取卵
std_lesion|生殖器病变|pelvis,skin|生殖器溃疡,生殖器疣,外生殖器赘生物,尿道流脓,尿道口流脓,外阴溃疡,生殖器疱疹,尖锐湿疣
joint_pain|关节痛|upper_limb,lower_limb|关节痛,关节疼,膝盖疼,膝关节痛,关节肿痛,关节僵硬,膝盖痛,关节肿大,多关节疼痛
back_pain|腰痛|back_waist|腰痛,腰疼,腰酸,腰背痛,腰部疼痛,腰酸背痛
neck_pain|颈肩痛|neck,back_waist|脖子疼,颈椎痛,颈部疼痛,肩颈痛,肩膀疼,颈肩痛,脖子僵硬,落枕,肩周疼
leg_numb|腿麻放射痛|lower_limb,back_waist|腿麻,下肢麻木,腿放射痛,坐骨神经痛,腰痛伴腿麻,腿部放射痛,腿又麻又痛,下肢放射痛
limb_numb|手麻|upper_limb|手麻,手指麻木,手脚麻木,手发麻,手指发麻,手掌麻,夜间手麻
trauma|外伤|whole,upper_limb,lower_limb,head|摔伤,外伤,受伤,扭伤,磕碰,碰伤,摔倒,跌倒,撞伤,车祸,摔了一跤,崴脚,崴了脚
fracture_sign|疑似骨折|upper_limb,lower_limb|骨折,肢体畸形,骨头断了,不能活动肢体,肿胀畸形,肢体变形,不能负重,骨裂
swelling_limb|单侧下肢肿胀|lower_limb|单侧腿肿,一侧小腿肿,小腿肿痛,单侧下肢肿胀,一条腿肿,左腿肿,右腿肿
muscle_pain|肌肉酸痛|whole|肌肉酸痛,全身酸痛,浑身疼,肌肉痛,全身肌肉痛,浑身酸痛
heel_pain|足跟痛|lower_limb|足跟痛,脚后跟疼,脚跟痛,晨起脚跟痛,足底痛
varicose|静脉曲张|lower_limb|静脉曲张,腿上青筋,血管凸起,小腿青筋,腿部血管迂曲
claudication|间歇性跛行|lower_limb|走路腿疼,间歇性跛行,腿发凉,走一段路腿痛,脚发凉
morning_stiff|晨僵|upper_limb,lower_limb|晨僵,早晨手指僵硬,早上关节僵硬,手指关节肿痛
rash|皮疹|skin|皮疹,起疹子,红疹,出疹,疹子,身上起红点,红斑,皮肤红斑
itch|皮肤瘙痒|skin|皮肤瘙痒,皮肤痒,瘙痒,全身发痒,浑身痒,越抓越痒
hives|风团|skin|荨麻疹,风团,起包很痒,风疹块,皮肤起风团,忽起忽消的包
acne|痤疮|skin,head|痘痘,青春痘,痤疮,粉刺,长痘,脸上长痘,满脸痘
hair_loss|脱发|skin,head|脱发,掉头发,头发稀疏,斑秃,头发大把掉,头顶变稀疏
blister|水疱|skin|水疱,起水泡,疱疹,皮肤起泡,水泡
herpes_zoster|带状疱疹|skin,chest|带状疱疹,缠腰龙,一侧皮肤刺痛起水疱,沿神经分布疱疹,一侧起簇状水疱
skin_lesion|皮肤肿物|skin|痣变大,黑痣,皮肤肿物,痣出血,色素痣变化,皮肤包块,脂肪瘤,皮下肿块,皮肤长东西
wart|疣|skin|疣,瘊子,寻常疣,脚底长疣,鸡眼,扁平疣
fungal|癣|skin|脚气,手癣,体癣,足癣,脱皮,甲癣,灰指甲,脚趾缝烂,股癣
eczema|湿疹|skin|湿疹,皮肤干燥脱屑,皮肤粗糙渗液,皮肤干燥,皮肤皲裂,皮炎,接触性皮炎,皮肤渗液结痂
allergic_swelling|口唇舌肿|head,ent,skin|嘴唇肿,喉头水肿,舌头肿,口唇肿胀,面部肿胀发痒,喉咙发紧,眼睑肿胀,口舌肿胀
burn|烫伤烧伤|skin,upper_limb,lower_limb|烫伤,烧伤,被开水烫,火焰烧伤,烫了,灼伤
wound|伤口|skin|伤口,割伤,划伤,被刀割,擦伤,伤口化脓,伤口感染,被钉子扎
bleeding_heavy|大出血|whole|大出血,出血不止,血流不止,血喷,血止不住,血流如注
insomnia|失眠|mind|失眠,睡不着,入睡困难,早醒,睡眠差,睡眠不好,整夜睡不着,多梦易醒
low_mood|情绪低落|mind|情绪低落,心情不好,抑郁,不开心,兴趣减退,闷闷不乐,高兴不起来,心情压抑,什么都不想做
anxiety|焦虑|mind|焦虑,紧张,担心,坐立不安,惊恐发作,莫名恐惧,心神不宁,濒死感,莫名害怕
hallucination|幻觉妄想|mind|幻听,幻觉,有人说话,被害妄想,疑神疑鬼,听到声音,觉得有人监视,胡言乱语
suicidal|自杀倾向|mind|不想活,想自杀,轻生,自杀,活着没意思,想结束生命,不想活了
memory_loss|记忆力下降|mind,head|记忆力下降,健忘,忘事,认不出人,记性差,总是忘记,迷路,反复问同样问题
compulsion|强迫|mind|强迫,反复洗手,反复检查,强迫思维,控制不住重复,控制不住的想法
attention_deficit|注意力不集中|mind|注意力不集中,多动,上课走神,坐不住,注意力差,爱动,冲动
addiction|成瘾依赖|mind|酗酒,戒酒,戒不掉,成瘾,吸毒,酒精依赖,药物依赖,网瘾,赌瘾
smoking|烟草依赖|mind,chest|想戒烟,烟瘾,戒烟,每天吸烟,烟瘾大,抽烟太多
crying_infant|婴儿哭闹|whole|宝宝哭闹,哭闹不止,夜啼,婴儿哭闹,宝宝一直哭,孩子哭闹不安
poor_feeding|吃奶差|whole|吃奶差,拒奶,不吃奶,奶量下降,宝宝不爱吃奶,吃奶少,孩子不爱吃饭
neonatal_jaundice|新生儿黄疸|skin,whole|新生儿黄疸,宝宝皮肤黄,宝宝黄疸,宝宝脸黄,新生儿皮肤黄
growth_delay|生长发育迟缓|whole|个子矮,发育迟缓,生长缓慢,身高偏矮,说话晚,长得慢,发育落后,性早熟,不长个子
thyroid_lump|颈前肿块|neck|脖子粗,颈前肿块,甲状腺结节,甲状腺肿大,脖子前面有包,甲状腺有结节
tremor|手抖|upper_limb,head|手抖,震颤,肢体抖动,静止时手抖,手颤抖,头部颤抖
stiffness|肢体僵硬|upper_limb,lower_limb|肢体僵硬,肌肉僵硬,动作迟缓,走路慢,走路小碎步,行动迟缓,面部表情少
hot_flash|潮热|whole,pelvis|潮热,烘热,更年期,绝经,烦躁易怒,潮热盗汗
hypoglycemia_sign|低血糖表现|whole|低血糖,饿得手抖心慌,空腹心慌手抖,饥饿手抖,饥饿出冷汗
polyuria_thirst_child|多饮多尿体重降|whole|多吃多饮多尿,吃多瘦,多吃但消瘦,越吃越瘦
dry_mouth|口干|mouth|口干,唾液少,嘴巴干,口干舌燥,口干眼干
eye_dry|眼干涩|eye|眼睛干涩,干眼,眼干,眼疲劳,视疲劳,眼睛酸胀,眼睛干,眼睛有异物感
checkup|健康体检|whole|体检,健康检查,例行检查,年度体检,入职体检,防癌筛查,肿瘤筛查,查体,做个检查
vaccine|疫苗接种|whole|打疫苗,接种疫苗,疫苗,打预防针,疫苗接种,打乙肝疫苗,打hpv疫苗
flatulence_infant|婴儿吐奶腹胀|abdomen|吐奶,溢奶,宝宝胀气,宝宝肠绞痛,宝宝便秘
""".strip()

SYMPTOMS: dict[str, dict] = {}
SYNONYM_INDEX: list[tuple[str, str]] = []  # (term, symptom_id)

for _line in _RAW.splitlines():
    _id, _name, _parts, _syn = _line.split("|")
    _terms = sorted({_name, *[s.strip() for s in _syn.split(",") if s.strip()]}, key=len, reverse=True)
    SYMPTOMS[_id] = {
        "id": _id,
        "name": _name,
        "parts": _parts.split(","),
        "synonyms": _terms,
        "question": f"您是否有「{_name}」的情况？",
    }
    for _t in _terms:
        SYNONYM_INDEX.append((_t, _id))

# 同义词按长度降序，保证最长匹配优先
SYNONYM_INDEX.sort(key=lambda x: len(x[0]), reverse=True)

# 人体部位分区 → 包含的症状部位标签
BODY_ZONES: list[dict] = [
    {"id": "head", "label": "头面部", "parts": ["head", "eye", "ent", "mouth"], "views": ["front", "back"]},
    {"id": "neck", "label": "颈部", "parts": ["neck"], "views": ["front", "back"]},
    {"id": "chest", "label": "胸部", "parts": ["chest"], "views": ["front"]},
    {"id": "abdomen", "label": "腹部", "parts": ["abdomen"], "views": ["front"]},
    {"id": "back_waist", "label": "腰背部", "parts": ["back_waist"], "views": ["back"]},
    {"id": "pelvis", "label": "盆腔/泌尿生殖", "parts": ["pelvis"], "views": ["front", "back"]},
    {"id": "upper_limb", "label": "上肢", "parts": ["upper_limb"], "views": ["front", "back"]},
    {"id": "lower_limb", "label": "下肢", "parts": ["lower_limb"], "views": ["front", "back"]},
    {"id": "skin", "label": "皮肤", "parts": ["skin"], "views": ["front", "back"]},
    {"id": "whole", "label": "全身", "parts": ["whole"], "views": ["front", "back"]},
    {"id": "mind", "label": "精神心理", "parts": ["mind"], "views": ["front", "back"]},
]


def symptoms_by_zone(zone_id: str) -> list[dict]:
    zone = next((z for z in BODY_ZONES if z["id"] == zone_id), None)
    if not zone:
        return []
    return [
        {"id": s["id"], "name": s["name"]}
        for s in SYMPTOMS.values()
        if any(p in zone["parts"] for p in s["parts"])
    ]
