#!/usr/bin/env python3
"""Build the Hokkien recording sentence list for the project lead.

Each sentence: (category, hanji, TL syllables with numeric citation tones).
TL format: words separated by spaces, syllables by '-', neutral-tone groups
after '--', phrase breaks marked by , . ? at word ends.
The script applies Taiwan Hokkien tone sandhi, counts phonetic coverage,
and writes Markdown + TXT deliverables.
"""
import re
from collections import Counter

SENTENCES = [
    # A 日常生活與家人
    ("A", "今仔日天氣真好，透早出日，微微仔風。", "kin1-a2-jit8 thinn1-khi3 tsin1 ho2, thau3-tsa2 tshut4-jit8, bi5-bi5-a2 hong1"),
    ("A", "阿爸食飽未？食飽矣，食一碗糜佮兩粒卵。", "a1-pah4 tsiah8-pa2--bue7? tsiah8-pa2--ah0, tsiah8 tsit8 uann2 mue5 kah4 nng7 liap8 nng7"),
    ("A", "阿母去市場買菜，買魚、買肉、閣買一斤糖。", "a1-bu2 khi3 tshi7-tiunn5 be2 tshai3, be2 hi5, be2 bah4, koh4 be2 tsit8 kin1 thng5"),
    ("A", "阮兜蹛佇台北，厝邊攏真好鬥陣。", "gun2 tau1 tua3 ti7 tai5-pak4, tshu3-pinn1 long2 tsin1 ho2 tau3-tin7"),
    ("A", "明仔載欲落雨，出門愛記得紮雨傘。", "bin5-a2-tsai3 beh4 loh8-hoo7, tshut4-mng5 ai3 ki3-tit4 tsah4 hoo7-suann3"),
    ("A", "這幾工較寒，愛穿較燒咧，毋通感冒。", "tsit4 kui2 kang1 khah4 kuann5, ai3 tshing7 khah4 sio1--leh0, m7-thang1 kam2-mo7"),
    ("A", "囡仔去學校讀冊，老師教𪜶寫字佮算數。", "gin2-a2 khi3 hak8-hau7 thak8 tsheh4, lau7-su1 ka3 in1 sia2 ji7 kah4 sng3-siau3"),
    ("A", "暗暝睏前愛啉一杯燒水，身體較爽快。", "am3-mi5 khun3 tsing5 ai3 lim1 tsit8 pue1 sio1-tsui2, sin1-the2 khah4 song2-khuai3"),
    ("A", "阮阿公上愛食滷肉飯，閣愛啉茶。", "gun2 a1-kong1 siong7 ai3 tsiah8 loo2-bah4-png7, koh4 ai3 lim1 te5"),
    ("A", "電話響矣，是阿姊打來的。", "tian7-ue7 hiang2--ah0, si7 a1-tsi2 phah4 lai5--e0"),
    ("A", "門口有人咧敲門，你去看是啥人。", "mng5-khau2 u7 lang5 leh4 kha3-mng5, li2 khi3 khuann3 si7 siann2-lang5"),
    ("A", "這領衫真媠，是佇佗買的？", "tsit4 niann2 siann1 tsin1 sui2, si7 ti7 toh4 be2--e0"),
    ("A", "我欲去病院看醫生，喉嚨有淡薄仔痛。", "gua2 beh4 khi3 pinn7-inn7 khuann3 i1-sing1, au5-lang5 u7 tam7-poh8-a2 thiann3"),
    ("A", "食飽飯愛散步，行三十分鐘上好。", "tsiah8-pa2 png7 ai3 san3-poo7, kiann5 sann1-tsap8 hun1-tsing1 siong7 ho2"),
    ("A", "厝內愛掃予清氣，桌頂的冊愛收好。", "tshu3-lai7 ai3 sau3 hoo7 tshing1-khi3, toh4-ting2--e0 tsheh4 ai3 siu1-ho2"),
    ("A", "阿媽煮的菜上好食，逐改攏食甲真飽。", "a1-ma2 tsu2--e0 tshai3 siong7 ho2 tsiah8, tak8-kai2 long2 tsiah8-kah4 tsin1 pa2"),
    ("A", "外口風真透，衫愛晾佇厝內。", "gua7-khau2 hong1 tsin1 thau3, siann1 ai3 lang7 ti7 tshu3-lai7"),
    ("A", "我今仔日欲去買一雙鞋，舊的穿甲破去矣。", "gua2 kin1-a2-jit8 beh4 khi3 be2 tsit8 siang1 ue5, ku7--e0 tshing7 kah4 phua3 khi3--ah0"),
    ("A", "孫仔真古錐，逐工攏來揣阿公耍。", "sun1-a2 tsin1 koo2-tsui1, tak8 kang1 long2 lai5 tshue7 a1-kong1 sng2"),
    ("A", "這馬幾點矣？下晡三點半，愛出門矣。", "tsit4-ma2 kui2 tiam2--ah0? e7-poo1 sann1 tiam2 puann3, ai3 tshut4-mng5--ah0"),
    ("A", "阮兜的貓仔真乖，暗時攏睏佇椅仔頂。", "gun2 tau1--e0 niau1-a2 tsin1 kuai1, am3-si5 long2 khun3 ti7 i2-a2 ting2"),
    ("A", "你食咖啡抑是啉茶？我啉茶就好。", "li2 tsiah8 ka1-pi1 ah8-si7 lim1 te5? gua2 lim1 te5 to7 ho2"),
    ("A", "路頂車真濟，過路愛看予清楚。", "loo7-ting2 tshia1 tsin1 tse7, kue3-loo7 ai3 khuann3 hoo7 tshing1-tsho2"),
    ("A", "阮兄佇高雄做工課，過年才轉來。", "gun2 hiann1 ti7 ko1-hiong5 tso3 kang1-khue3, kue3-ni5 tsiah4 tng2-lai5"),
    ("A", "今仔日的月娘真圓，咱來去外口行行咧。", "kin1-a2-jit8--e0 gueh8-niu5 tsin1 inn5, lan2 lai5-khi3 gua7-khau2 kiann5-kiann5--leh0"),
    ("A", "囡仔哭矣，可能是枵矣，緊予伊食奶。", "gin2-a2 khau3--ah0, kho2-ling5 si7 iau1--ah0, kin2 hoo7 i1 tsiah8 ling1"),
    ("A", "這間厝起甲真媠，門口閣有種花。", "tsit4 king1 tshu3 khi2 kah4 tsin1 sui2, mng5-khau2 koh4 u7 tsing3 hue1"),
    ("A", "我昨昏去看朋友，𪜶兜蹛佇台南。", "gua2 tsa1-hng1 khi3 khuann3 ping5-iu2, in1 tau1 tua3 ti7 tai5-lam5"),
    # B 鼻化元音與成音節鼻音
    ("B", "衫褲愛洗予清氣，晾佇日頭跤曝。", "siann1-khoo3 ai3 se2 hoo7 tshing1-khi3, lang7 ti7 jit8-thau5-kha1 phak8"),
    ("B", "伊病矣，佇病院蹛三工矣。", "i1 pinn7--ah0, ti7 pinn7-inn7 tua3 sann1 kang1--ah0"),
    ("B", "天頂的雲真白，親像棉花仝款。", "thinn1-ting2--e0 hun5 tsin1 peh8, tshin1-tshiunn7 mi5-hue1 kang7-khuan2"),
    ("B", "三碗飯、兩碗湯，逐家攏食甲飽飽。", "sann1 uann2 png7, nng7 uann2 thng1, tak8-ke1 long2 tsiah8 kah4 pa2-pa2"),
    ("B", "羊仔佇山頂食草，狗仔佇邊仔顧。", "iunn5-a2 ti7 suann1-ting2 tsiah8 tshau2, kau2-a2 ti7 pinn1-a2 koo3"),
    ("B", "我想欲去海邊行行咧，吹吹海風。", "gua2 siunn7 beh4 khi3 hai2-pinn1 kiann5-kiann5--leh0, tshue1-tshue1 hai2-hong1"),
    ("B", "驚甲規身軀汗，緊坐落來歇睏。", "kiann1 kah4 kui1 sin1-khu1 kuann7, kin2 tse7-loh8-lai5 hioh4-khun3"),
    ("B", "親情朋友攏來矣，厝內真鬧熱。", "tshin1-tsiann5 ping5-iu2 long2 lai5--ah0, tshu3-lai7 tsin1 nau7-jiat8"),
    ("B", "黃先生毋去黃龜港，伊欲去基隆。", "ng5 sian1-sinn1 m7 khi3 ng5-ku1-kang2, i1 beh4 khi3 ke1-lang5"),
    ("B", "毋通隨便食路邊擔的物件，較無衛生。", "m7-thang1 sui5-pian7 tsiah8 loo7-pinn1-tann3--e0 mih8-kiann7, khah4 bo5 ue7-sing1"),
    ("B", "門關起來，風才袂透入來。", "mng5 kuainn1--khi2-lai5, hong1 tsiah4 bue7 thau3 jip8-lai5"),
    ("B", "阮兜的門真大，車會當駛入去。", "gun2 tau1--e0 mng5 tsin1 tua7, tshia1 e7-tang3 sai2 jip8-khi3"),
    ("B", "湯愛趁燒啉，冷去就歹啉矣。", "thng1 ai3 than3 sio1 lim1, ling2 khi3 to7 phai2 lim1--ah0"),
    ("B", "黃色的花開甲真媠，芳味真好。", "ng5-sik4--e0 hue1 khui1 kah4 tsin1 sui2, phang1-bi7 tsin1 ho2"),
    ("B", "伊問我欲去佗，我講欲去市場。", "i1 mng7 gua2 beh4 khi3 toh4, gua2 kong2 beh4 khi3 tshi7-tiunn5"),
    ("B", "遠遠看著一隻船，慢慢仔駛過來。", "hng7-hng7 khuann3--tioh8 tsit8 tsiah4 tsun5, ban7-ban7-a2 sai2 kue3-lai5"),
    ("B", "秧仔青青，田裡水真清。", "ng1-a2 tshinn1-tshinn1, tshân5-lai7 tsui2 tsin1 tshing1"),
    ("B", "阮阿媽會曉做粿，過年攏做真濟。", "gun2 a1-ma2 e7-hiau2 tso3 kue2, kue3-ni5 long2 tso3 tsin1 tse7"),
    ("B", "這領褲較短，彼領較長。", "tsit4 niann2 khoo3 khah4 te2, hit4 niann2 khah4 tng5"),
    ("B", "病愛看醫生，毋通拖。", "pinn7 ai3 khuann3 i1-sing1, m7-thang1 thua1"),
    ("B", "雞仔生卵，鴨仔嘛生卵。", "ke1-a2 sinn1 nng7, ah4-a2 ma7 sinn1 nng7"),
    ("B", "糖愛囥佇罐仔內，較袂受潮。", "thng5 ai3 khng3 ti7 kuan3-a2 lai7, khah4 bue7 siu7-tiau5"),
    ("B", "阮兜蹛佇巷仔內，較清靜。", "gun2 tau1 tua3 ti7 hang7-a2 lai7, khah4 tshing1-tsing7"),
    ("B", "囡仔的衫愛買較大領的。", "gin2-a2--e0 siann1 ai3 be2 khah4 tua7 niann2--e0"),
    ("B", "天氣變化真大，早暗愛加穿一領。", "thinn1-khi3 pian3-hua3 tsin1 tua7, tsa2-am3 ai3 ke1 tshing7 tsit8 niann2"),
    ("B", "伊的聲音真好聽，唱歌真好聽。", "i1--e0 siann1-im1 tsin1 ho2 thiann1, tshiunn3-kua1 tsin1 ho2 thiann1"),
    # C 入聲專攻
    ("C", "十个人來食飯，桌頂真鬧熱。", "tsap8 e5 lang5 lai5 tsiah8-png7, toh4-ting2 tsin1 nau7-jiat8"),
    ("C", "這个方法真合用，逐家攏講好。", "tsit4 e5 hong1-huat4 tsin1 hap8-iong7, tak8-ke1 long2 kong2 ho2"),
    ("C", "一工食三頓，身體才會勇。", "tsit8 kang1 tsiah8 sann1 tng3, sin1-the2 tsiah4 e7 iong2"),
    ("C", "日頭出來矣，緊起來做工課。", "jit8-thau5 tshut4-lai5--ah0, kin2 khi2-lai5 tso3 kang1-khue3"),
    ("C", "七月半愛拜拜，逐家攏轉來。", "tshit4-gueh8-puann3 ai3 pai3-pai3, tak8-ke1 long2 tng2-lai5"),
    ("C", "伊失去一隻筆，揣無矣。", "i1 sit4-khi3 tsit8 tsiah4 pit4, tshue7 bo5--ah0"),
    ("C", "六月天真熱，愛啉較濟水。", "lak8-gueh8-thinn1 tsin1 juah8, ai3 lim1 khah4 tse7 tsui2"),
    ("C", "國家的代誌，逐家攏關心。", "kok4-ka1--e0 tai7-tsi3, tak8-ke1 long2 kuan1-sim1"),
    ("C", "目睭愛顧好，毋通看傷久的手機。", "bak8-tsiu1 ai3 koo3 ho2, m7-thang1 khuann3 siunn1 ku2--e0 tshiu2-ki1"),
    ("C", "綠色的樹葉，真顧目睭。", "lik8-sik4--e0 tshiu7-hioh8, tsin1 koo3 bak8-tsiu1"),
    ("C", "食肉愛配菜，較健康。", "tsiah8 bah4 ai3 phue3 tshai3, khah4 kian7-khong1"),
    ("C", "白色的衫真清氣，毋過較歹洗。", "peh8-sik4--e0 siann1 tsin1 tshing1-khi3, m7-koh4 khah4 phai2 se2"),
    ("C", "客廳真大，囥一組桌椅。", "kheh4-thiann1 tsin1 tua7, khng3 tsit8 tsoo1 toh4-i2"),
    ("C", "冊愛讀，字愛寫，學問才會進步。", "tsheh4 ai3 thak8, ji7 ai3 sia2, hak8-bun7 tsiah4 e7 tsin3-poo7"),
    ("C", "學台語愛開喙講，毋通驚講毋著。", "oh8 tai5-gi2 ai3 khui1-tshui3 kong2, m7-thang1 kiann1 kong2 m7-tioh8"),
    ("C", "這隻鴨真肥，煮湯上好。", "tsit4 tsiah4 ah4 tsin1 pui5, tsu2-thng1 siong7 ho2"),
    ("C", "藥愛照三頓食，毋通亂食。", "ioh8 ai3 tsiau3 sann1 tng3 tsiah8, m7-thang1 luan7 tsiah8"),
    ("C", "阮兜的厝起佇山跤，空氣真好。", "gun2 tau1--e0 tshu3 khi2 ti7 suann1-kha1, khong1-khi3 tsin1 ho2"),
    ("C", "一百箍買一斤菜，這馬真貴。", "tsit8 pah4 khoo1 be2 tsit8 kin1 tshai3, tsit4-ma2 tsin1 kui3"),
    ("C", "伊寫字真媠，逐家攏呵咾。", "i1 sia2-ji7 tsin1 sui2, tak8-ke1 long2 o1-lo2"),
    ("C", "熱天愛食西瓜，退火閣解渴。", "juah8-thinn1 ai3 tsiah8 si1-kue1, the3-hue2 koh4 kai2-khuah4"),
    ("C", "這條路真直，行到底就是市場。", "tsit4 tiau5 loo7 tsin1 tit8, kiann5 kau3 te2 to7 si7 tshi7-tiunn5"),
    ("C", "力氣愛留淡薄，毋通做甲傷忝。", "lat8-khi3 ai3 lau5 tam7-poh8, m7-thang1 tso3 kah4 siunn1 thiam2"),
    ("C", "逐工愛運動，身體才會勇健。", "tak8 kang1 ai3 un7-tong7, sin1-the2 tsiah4 e7 iong2-kiann7"),
    ("C", "這本冊真厚，愛慢慢仔讀。", "tsit4 pun2 tsheh4 tsin1 kau7, ai3 ban7-ban7-a2 thak8"),
    ("C", "伊講話真實在，逐家攏相信伊。", "i1 kong2-ue7 tsin1 sit8-tsai7, tak8-ke1 long2 siong1-sin3 i1"),
    ("C", "學校的操場真闊，囡仔佇遐走跳。", "hak8-hau7--e0 tshau1-tiunn5 tsin1 khuah4, gin2-a2 ti7 hia1 tsau2-thiau3"),
    ("C", "昨昏落大雨，路頂攏是水。", "tsa1-hng1 loh8 tua7-hoo7, loo7-ting2 long2 si7 tsui2"),
    ("C", "這隻狗仔真乖，毋亂吠。", "tsit4 tsiah4 kau2-a2 tsin1 kuai1, m7 luan7 pui7"),
    ("C", "阮阿爸的畫真有名，逐家攏呵咾。", "gun2 a1-pah4--e0 ue7 tsin1 u7-mia5, tak8-ke1 long2 o1-lo2"),
    # D 聲母對比、輕聲與仔尾
    ("D", "馬佮牛攏是農家的好幫手。", "be2 kah4 gu5 long2 si7 long5-ka1--e0 ho2 pang1-tshiu2"),
    ("D", "無米通煮飯，愛去買。", "bo5 bi2 thang1 tsu2-png7, ai3 khi3 be2"),
    ("D", "五个人坐一桌，拄拄好。", "goo7 e5 lang5 tse7 tsit8 toh4, tu2-tu2 ho2"),
    ("D", "日頭出來，熱甲人欲昏去。", "jit8-thau5 tshut4-lai5, juah8 kah4 lang5 beh4 hun1 khi3"),
    ("D", "阮兜的牛佇田裡食草。", "gun2 tau1--e0 gu5 ti7 tshân5-lai7 tsiah8 tshau2"),
    ("D", "哥仔佮姑仔攏轉來矣。", "ko1-a2 kah4 koo1-a2 long2 tng2-lai5--ah0"),
    ("D", "高山頂的風真透，愛穿較厚咧。", "ko1-suann1-ting2--e0 hong1 tsin1 thau3, ai3 tshing7 khah4 kau7--leh0"),
    ("D", "抱囡仔愛細膩，毋通摔著。", "phoo7 gin2-a2 ai3 se3-ji7, m7-thang1 siap4--tioh8"),
    ("D", "食起來真好食，你嘛食看覓咧。", "tsiah8--khi2-lai5 tsin1 ho2 tsiah8, li2 ma7 tsiah8 khuann3-mai7--leh0"),
    ("D", "我看著伊佇路口等車。", "gua2 khuann3--tioh8 i1 ti7 loo7-khau2 tan2 tshia1"),
    ("D", "坐落來歇睏一下，啉杯茶。", "tse7--loh8-lai5 hioh4-khun3 tsit8--e7, lim1 pue1 te5"),
    ("D", "冊囥佇桌頂，莫提去。", "tsheh4 khng3 ti7 toh4-ting2, bok8 theh8 khi3"),
    ("D", "狗仔佮貓仔攏真古錐。", "kau2-a2 kah4 niau1-a2 long2 tsin1 koo2-tsui1"),
    ("D", "囡仔佇公園耍，笑甲真歡喜。", "gin2-a2 ti7 kong1-hng5 sng2, tshio3 kah4 tsin1 huann1-hi2"),
    ("D", "椅仔真輕，會當搬去外口。", "i2-a2 tsin1 khin1, e7-tang3 puann1 khi3 gua7-khau2"),
    ("D", "魚仔佇水裡泅，泅甲真緊。", "hi5-a2 ti7 tsui2-lai7 siu5, siu5 kah4 tsin1 kin2"),
    ("D", "阮阿兄佇台北做工課，阮阿姊佇台中。", "gun2 a1-hiann1 ti7 tai5-pak4 tso3 kang1-khue3, gun2 a1-tsi2 ti7 tai5-tiong1"),
    ("D", "這隻鳥仔真媠，唱歌真好聽。", "tsit4 tsiah4 tsiau2-a2 tsin1 sui2, tshiunn3-kua1 tsin1 ho2 thiann1"),
    ("D", "阿爸轉來矣，手提一包餅。", "a1-pah4 tng2-lai5--ah0, tshiu2 theh8 tsit8 pau1 piann2"),
    ("D", "伊講甲真歡喜，逐家攏笑出來。", "i1 kong2 kah4 tsin1 huann1-hi2, tak8-ke1 long2 tshio3--tshut4-lai5"),
    ("D", "門開開，風吹入來真涼。", "mng5 khui1-khui1, hong1 tshue1 jip8-lai5 tsin1 liang5"),
    ("D", "阮兜的田種稻仔，年年攏豐收。", "gun2 tau1--e0 tshân5 tsing3 tiu7-a2, ni5-ni5 long2 hong1-siu1"),
    ("D", "錢愛省省仔用，毋通亂開。", "tsinn5 ai3 sing2-sing2-a2 iong7, m7-thang1 luan7 khai1"),
    ("D", "伊行路真緊，我綴袂著。", "i1 kiann5-loo7 tsin1 kin2, gua2 tue3 bue7-tioh8"),
    ("D", "桌仔頂囥一杯水，莫拍翻。", "toh4-a2 ting2 khng3 tsit8 pue1 tsui2, bok8 phah4-huan1"),
    ("D", "囡仔愛讀冊，毋通逐工耍手機。", "gin2-a2 ai3 thak8-tsheh4, m7-thang1 tak8 kang1 sng2 tshiu2-ki1"),
    # E 新聞播客語域＋數字日期
    ("E", "今仔日是十二月十四，禮拜一，天氣晴。", "kin1-a2-jit8 si7 tsap8-ji7-gueh8 tsap8-si3, le2-pai3 it4, thinn1-khi3 tsing5"),
    ("E", "明仔載下晡有機會落雨，出門愛紮傘。", "bin5-a2-tsai3 e7-poo1 u7 ki1-hue7 loh8-hoo7, tshut4-mng5 ai3 tsah4 suann3"),
    ("E", "台灣的經濟今年成長百分之三。", "tai5-uan5--e0 king1-tse3 kin1-ni5 sing5-tng2 pah4-hun1-tsi1 sann1"),
    ("E", "市場的菜價起起落落，逐家攏關心。", "tshi7-tiunn5--e0 tshai3-ke3 khi2-khi2-loh8-loh8, tak8-ke1 long2 kuan1-sim1"),
    ("E", "醫生講，逐工愛運動三十分鐘。", "i1-sing1 kong2, tak8 kang1 ai3 un7-tong7 sann1-tsap8 hun1-tsing1"),
    ("E", "這幅畫是山水畫，畫甲真有意境。", "tsit4 pak4 ue7 si7 suann1-tsui2-ue7, ue7 kah4 tsin1 u7 i3-king2"),
    ("E", "畫家用墨佮宣紙，畫出台灣的山。", "ue7-ka1 iong7 bak8 kah4 suan1-tsua2, ue7 tshut4 tai5-uan5--e0 suann1"),
    ("E", "藝術是生活的一部分，予人心情變好。", "ge7-sut8 si7 sing1-uat8--e0 tsit8 poo7-hun7, hoo7 lang5 sim1-tsing5 pian3 ho2"),
    ("E", "音樂會佇禮拜六下晡三點開始。", "im1-gak8-hue7 ti7 le2-pai3-lak8 e7-poo1 sann1 tiam2 khai1-si2"),
    ("E", "阮阿爸以前是美術老師，教囡仔畫圖。", "gun2 a1-pah4 i2-tsing5 si7 bi2-sut8 lau7-su1, ka3 gin2-a2 ue7-too5"),
    ("E", "科學家發現一粒新的星，佇真遠的所在。", "kho1-hak8-ka1 huat4-hian7 tsit8 liap8 sin1--e0 tshenn1, ti7 tsin1 hng7--e0 soo2-tsai7"),
    ("E", "海洋的塑膠真濟，愛減少使用。", "hai2-iunn5--e0 sok4-ka1 tsin1 tse7, ai3 kiam2-tsio2 su2-iong7"),
    ("E", "農民種的稻仔今年收成真好。", "long5-bin5 tsing3--e0 tiu7-a2 kin1-ni5 siu1-sing5 tsin1 ho2"),
    ("E", "學生考試考甲真好，老師呵咾𪜶。", "hak8-sing1 kho2-tshi3 kho2 kah4 tsin1 ho2, lau7-su1 o1-lo2 in1"),
    ("E", "這條新聞講，油價明仔載欲起價。", "tsit4 tiau5 sin1-bun5 kong2, iu5-ke3 bin5-a2-tsai3 beh4 khi2-ke3"),
    ("E", "政府講欲修路，予逐家較方便。", "tsing3-hu2 kong2 beh4 siu1-loo7, hoo7 tak8-ke1 khah4 hong1-pian7"),
    ("E", "老人愛顧身體，寒天愛穿較燒咧。", "lau7-lang5 ai3 koo3 sin1-the2, kuann5-thinn1 ai3 tshing7 khah4 sio1--leh0"),
    ("E", "啉水愛啉予夠，一工八杯上好。", "lim1-tsui2 ai3 lim1 hoo7 kau3, tsit8 kang1 peh4 pue1 siong7 ho2"),
    ("E", "逐工透早六點，阮阿媽就起來運動。", "tak8 kang1 thau3-tsa2 lak8 tiam2, gun2 a1-ma2 to7 khi2-lai5 un7-tong7"),
    ("E", "今年的冬天較寒，愛注意保暖。", "kin1-ni5--e0 tang1-thinn1 khah4 kuann5, ai3 tsu3-i3 po2-luan2"),
    ("E", "以上是今仔日的頭條，感謝收聽。", "i2-siong7 si7 kin1-a2-jit8--e0 thau5-tiau5, kam2-sia7 siu1-thiann1"),
    ("E", "咱明仔載仝時間再會。", "lan2 bin5-a2-tsai3 kang7 si5-kan1 tsai3-hue7"),
    ("E", "這馬是透早九點，天氣二十五度。", "tsit4-ma2 si7 thau3-tsa2 kau2 tiam2, thinn1-khi3 ji7-tsap8-goo7 too7"),
    ("E", "一斤豬肉兩百箍，較舊年貴淡薄仔。", "tsit8 kin1 ti1-bah4 nng7-pah4 khoo1, khah4 ku7-ni5 kui3 tam7-poh8-a2"),
    ("E", "阮兜有五个人，阿爸、阿母佮三個囡仔。", "gun2 tau1 u7 goo7 e5 lang5, a1-pah4, a1-bu2 kah4 sann1 e5 gin2-a2"),
    ("E", "這本冊有三百頁，我讀一半矣。", "tsit4 pun2 tsheh4 u7 sann1-pah4 iah8, gua2 thak8 tsit8-puann3--ah0"),
    ("E", "飛機下晡四點半起飛，愛提早到機場。", "pue1-ki1 e7-poo1 si3 tiam2 puann3 khi2-pue1, ai3 the5-tsa2 kau3 ki1-tiunn5"),
    ("E", "電話號碼愛記予牢，毋通拍毋見。", "tian7-ue7 ho7-be2 ai3 ki3 hoo7 tiau5, m7-thang1 phah4 m7-kinn3"),
    ("E", "逐家攏愛守規矩，過路愛看紅綠燈。", "tak8-ke1 long2 ai3 siu2 kui1-ki2, kue3-loo7 ai3 khuann3 ang5-lik8-ting1"),
    ("E", "學習台語真趣味，逐工學一句。", "hak8-sip8 tai5-gi2 tsin1 tshu3-bi7, tak8 kang1 oh8 tsit8 ku3"),
    ("E", "阮阿爸聽新聞上愛聽藝術佮醫學的。", "gun2 a1-pah4 thiann1 sin1-bun5 siong7 ai3 thiann1 ge7-sut8 kah4 i1-hak8--e0"),
    # F 變調路徑補充
    ("F", "山頂的風真透，雲飛甲真緊。", "suann1-ting2--e0 hong1 tsin1 thau3, hun5 pue1 kah4 tsin1 kin2"),
    ("F", "我買一本新冊，送予阮小弟。", "gua2 be2 tsit8 pun2 sin1 tsheh4, sang3 hoo7 gun2 sio2-ti7"),
    ("F", "伊的衫真媠，逐家攏講好看。", "i1--e0 siann1 tsin1 sui2, tak8-ke1 long2 kong2 ho2-khuann3"),
    ("F", "逐工愛笑，日子才會快活。", "tak8 kang1 ai3 tshio3, jit8-tsi2 tsiah4 e7 khuai3-uat8"),
    ("F", "阮兜的狗仔真忠心，逐工顧門口。", "gun2 tau1--e0 kau2-a2 tsin1 tiong1-sim1, tak8 kang1 koo3 mng5-khau2"),
    ("F", "這條溪的水真清，魚真濟。", "tsit4 tiau5 khe1--e0 tsui2 tsin1 tshing1, hi5 tsin1 tse7"),
    ("F", "阿母的手藝真好，煮啥攏好食。", "a1-bu2--e0 tshiu2-ge7 tsin1 ho2, tsu2 siann2 long2 ho2 tsiah8"),
    ("F", "我欲學畫圖，逐工練習一小時。", "gua2 beh4 oh8 ue7-too5, tak8 kang1 lian7-sip8 tsit8 sio2-si5"),
    ("F", "暗時看星，逐粒攏真光。", "am3-si5 khuann3 tshenn1, tak8 liap8 long2 tsin1 kng1"),
    ("F", "阮阿爸講，畫圖愛有耐心。", "gun2 a1-pah4 kong2, ue7-too5 ai3 u7 nai7-sim1"),
    # G 補強：句尾入聲、enn、j 聲母
    ("G", "這馬拄拄十點十，愛出門矣。", "tsit4-ma2 tu2-tu2 tsap8 tiam2 tsap8, ai3 tshut4-mng5--ah0"),
    ("G", "這領衫佮我真合。", "tsit4 niann2 siann1 kah4 gua2 tsin1 hap8"),
    ("G", "桌頂囥一罐汁。", "toh4-ting2 khng3 tsit8 kuan3 tsiap4"),
    ("G", "伊插一蕊花佇頭殼頂。", "i1 tshap4 tsit8 lui2 hue1 ti7 thau5-khak4-ting2"),
    ("G", "阮阿公今年八十六。", "gun2 a1-kong1 kin1-ni5 peh4-tsap8-lak8"),
    ("G", "這種藥有毒。", "tsit4 tsiong2 ioh8 u7 tok8"),
    ("G", "桌仔有四角。", "toh4-a2 u7 si3 kak4"),
    ("G", "阮愛阮的國。", "gun2 ai3 gun2--e0 kok4"),
    ("G", "伊真骨力。", "i1 tsin1 kut4-lat8"),
    ("G", "這馬是禮拜一。", "tsit4-ma2 si7 le2-pai3 it4"),
    ("G", "今仔日是好日。", "kin1-a2-jit8 si7 ho2 jit8"),
    ("G", "這隻是毛筆。", "tsit4 tsiah4 si7 mo5-pit4"),
    ("G", "伊講的攏是實。", "i1 kong2--e0 long2 si7 sit8"),
    ("G", "嬰仔佇睏，毋通吵伊。", "enn1-a2 ti7 khun3, m7-thang1 tshau2 i1"),
    ("G", "青菜愛洗予清氣。", "tshenn1-tshai3 ai3 se2 hoo7 tshing1-khi3"),
    ("G", "星佇天頂真光。", "tshenn1 ti7 thinn1-ting2 tsin1 kng1"),
    ("G", "病人愛歇睏較濟。", "penn7-lang5 ai3 hioh4-khun3 khah4 tse7"),
    ("G", "生菜真青。", "senn1-tshai3 tsin1 tshenn1"),
    ("G", "熱天啉涼的真爽快。", "juah8-thinn1 lim1 liang5--e0 tsin1 song2-khuai3"),
    ("G", "日子過甲真緊。", "jit8-tsi2 kue3 kah4 tsin1 kin2"),
    ("G", "人情世事愛學。", "jin5-tsing5 se3-su7 ai3 oh8"),
]

CAT_NAMES = {
    "A": "日常生活與家人",
    "B": "鼻化元音與成音節鼻音",
    "C": "入聲專攻（-p／-t／-k／-h）",
    "D": "聲母對比、輕聲與仔尾",
    "E": "新聞播客語域＋數字日期",
    "F": "變調路徑補充",
    "G": "補強（句尾入聲、enn、j 聲母）",
}

SANDHI = {1: 7, 7: 3, 3: 2, 2: 1, 5: 7}

# 華語翻譯，與 SENTENCES 同順序（輔助理解，錄音唸台語句、不要唸華語）
TRANSLATIONS = [
    "今天天氣真好，早上出太陽，微微的風。", "爸爸吃飽了嗎？吃飽了，吃了一碗粥和兩顆蛋。",
    "媽媽去市場買菜，買魚、買肉、還買一斤糖。", "我們家住在台北，鄰居都很好相處。",
    "明天會下雨，出門記得帶雨傘。", "這幾天比較冷，要穿暖一點，不要感冒。",
    "小孩去學校讀書，老師教他們寫字和算數。", "晚上睡前喝一杯熱水，身體比較舒服。",
    "我爺爺最愛吃滷肉飯，還愛喝茶。", "電話響了，是姊姊打來的。",
    "門口有人敲門，你去看是誰。", "這件衣服真漂亮，是在哪裡買的？",
    "我要去醫院看醫生，喉嚨有點痛。", "吃飽飯要散步，走三十分鐘最好。",
    "家裡要掃乾淨，桌上的書要收好。", "奶奶煮的菜最好吃，每次都吃得很飽。",
    "外面風很大，衣服要晾在家裡。", "我今天要去買一雙鞋，舊的穿破了。",
    "孫子真可愛，每天都來找爺爺玩。", "現在幾點了？下午三點半，要出門了。",
    "我們家的貓真乖，晚上都睡在椅子上。", "你喝咖啡還是喝茶？我喝茶就好。",
    "路上車很多，過馬路要看清楚。", "我哥哥在高雄工作，過年才回來。",
    "今天的月亮真圓，我們去外面走走。", "小孩哭了，可能是餓了，快給他喝奶。",
    "這間房子蓋得真漂亮，門口還種了花。", "我昨天去看朋友，他們家住在台南。",
    "衣服要洗乾淨，晾在太陽下曬。", "他生病了，在醫院住了三天。",
    "天上的雲真白，像棉花一樣。", "三碗飯、兩碗湯，大家都吃得飽飽的。",
    "羊在山上吃草，狗在旁邊看顧。", "我想去海邊走走，吹吹海風。",
    "嚇得滿身汗，快坐下來休息。", "親戚朋友都來了，家裡真熱鬧。",
    "黃先生不去黃龜港，他要去基隆。", "不要隨便吃路邊攤的東西，比較不衛生。",
    "門關起來，風才不會吹進來。", "我們家的門真大，車可以開進去。",
    "湯要趁熱喝，冷了就不好喝了。", "黃色的花開得真漂亮，香味真好。",
    "他問我要去哪裡，我說要去市場。", "遠遠看到一艘船，慢慢地開過來。",
    "秧苗青青，田裡的水真清。", "我奶奶會做粿，過年都做很多。",
    "這件褲子比較短，那件比較長。", "生病要看醫生，不要拖。",
    "雞生蛋，鴨也生蛋。", "糖要放在罐子裡，比較不會受潮。",
    "我們家住在巷子裡，比較安靜。", "小孩的衣服要買大件一點的。",
    "天氣變化真大，早晚要多穿一件。", "他的聲音真好聽，唱歌真好聽。",
    "十個人來吃飯，桌上真熱鬧。", "這個方法真好用，大家都說好。",
    "一天吃三餐，身體才會強壯。", "太陽出來了，快起來工作。",
    "中元節要拜拜，大家都回來。", "他弄丟一支筆，找不到了。",
    "六月天真熱，要多喝水。", "國家的事，大家都關心。",
    "眼睛要顧好，不要看太久手機。", "綠色的樹葉，真顧眼睛。",
    "吃肉要配菜，比較健康。", "白色的衣服真乾淨，不過比較難洗。",
    "客廳真大，放一組桌椅。", "書要讀，字要寫，學問才會進步。",
    "學台語要開口講，不要怕講錯。", "這隻鴨真肥，煮湯最好。",
    "藥要照三餐吃，不要亂吃。", "我們家的房子蓋在山腳下，空氣真好。",
    "一百塊買一斤菜，現在真貴。", "他寫字真漂亮，大家都稱讚。",
    "熱天要吃西瓜，退火又解渴。", "這條路真直，走到底就是市場。",
    "力氣要留一點，不要做得太累。", "每天要運動，身體才會健康。",
    "這本書真厚，要慢慢讀。", "他講話真實在，大家都相信他。",
    "學校的操場真寬，小孩在那裡跑跳。", "昨天下大雨，路上都是水。",
    "這隻狗真乖，不亂叫。", "我爸爸的畫真有名，大家都稱讚。",
    "馬和牛都是農家的好幫手。", "沒有米煮飯，要去買。",
    "五個人坐一桌，剛剛好。", "太陽出來，熱得人快昏倒。",
    "我們家的牛在田裡吃草。", "哥哥和姑姑都回來了。",
    "高山上的風真大，要穿厚一點。", "抱小孩要小心，不要摔到。",
    "吃起來真好吃，你也吃吃看。", "我看到他在路口等車。",
    "坐下來休息一下，喝杯茶。", "書放在桌上，不要拿走。",
    "狗和貓都真可愛。", "小孩在公園玩，笑得真開心。",
    "椅子真輕，可以搬到外面。", "魚在水裡游，游得真快。",
    "我哥哥在台北工作，我姊姊在台中。", "這隻鳥真漂亮，唱歌真好聽。",
    "爸爸回來了，手拿一包餅。", "他講得真開心，大家都笑出來。",
    "門開著，風吹進來真涼。", "我們家的田種稻子，年年都豐收。",
    "錢要省著用，不要亂花。", "他走路真快，我跟不上。",
    "桌上放一杯水，不要打翻。", "小孩要讀書，不要每天玩手機。",
    "今天是十二月十四日，星期一，天氣晴。", "明天下午可能下雨，出門要帶傘。",
    "台灣的經濟今年成長百分之三。", "市場的菜價起起落落，大家都關心。",
    "醫生說，每天要運動三十分鐘。", "這幅畫是山水畫，畫得真有意境。",
    "畫家用墨和宣紙，畫出台灣的山。", "藝術是生活的一部分，讓人心情變好。",
    "音樂會在星期六下午三點開始。", "我爸爸以前是美術老師，教小孩畫圖。",
    "科學家發現一顆新的星星，在很遠的地方。", "海洋的塑膠真多，要減少使用。",
    "農民種的稻子今年收成真好。", "學生考試考得真好，老師稱讚他們。",
    "這條新聞說，油價明天要漲價。", "政府說要修路，讓大家比較方便。",
    "老人要顧身體，冬天要穿暖一點。", "喝水要喝夠，一天八杯最好。",
    "每天早上六點，我奶奶就起來運動。", "今年的冬天比較冷，要注意保暖。",
    "以上是今天的頭條，感謝收聽。", "我們明天同一時間再見。",
    "現在是早上九點，天氣二十五度。", "一斤豬肉兩百塊，比去年貴一點。",
    "我們家有五個人，爸爸、媽媽和三個小孩。", "這本書有三百頁，我讀一半了。",
    "飛機下午四點半起飛，要提早到機場。", "電話號碼要記牢，不要弄丟。",
    "大家都要守規矩，過馬路要看紅綠燈。", "學台語真有趣，每天學一句。",
    "我爸爸聽新聞最愛聽藝術和醫學的。",
    "山上的風真大，雲飛得真快。", "我買一本新書，送給我弟弟。",
    "他的衣服真漂亮，大家都說好看。", "每天要笑，日子才會快樂。",
    "我們家的狗真忠心，每天顧門口。", "這條溪的水真清，魚真多。",
    "媽媽的手藝真好，煮什麼都好吃。", "我要學畫圖，每天練習一小時。",
    "晚上看星星，每顆都真亮。", "我爸爸說，畫圖要有耐心。",
    "現在剛好十點十分，要出門了。", "這件衣服和我真合身。",
    "桌上放一罐果汁。", "他插一朵花在頭上。",
    "我爺爺今年八十六歲。", "這種藥有毒。",
    "桌子有四個角。", "我們愛我們的國家。",
    "他真勤勞。", "現在是星期一。",
    "今天是好日子。", "這支是毛筆。",
    "他講的都是實話。", "嬰兒在睡覺，不要吵他。",
    "青菜要洗乾淨。", "星星在天上真亮。",
    "病人要多休息。", "生菜真青綠。",
    "熱天喝涼的真舒服。", "日子過得真快。",
    "人情世事要學。",
]

# 難字注：台語詞 -> (台羅數字調, 華語意思)
HARD_WORDS = {
    "𪜶": ("in1", "他們"), "糜": ("mue5", "粥"), "枵": ("iau1", "餓"),
    "古錐": ("koo2-tsui1", "可愛"), "鬧熱": ("nau7-jiat8", "熱鬧"),
    "揣": ("tshue7", "找"), "拄拄": ("tu2-tu2", "剛剛好"),
    "呵咾": ("o1-lo2", "稱讚"), "骨力": ("kut4-lat8", "勤勞"),
    "嬰仔": ("enn1-a2", "嬰兒"), "紮": ("tsah4", "帶（傘）"),
    "蹛": ("tua3", "住"), "厝邊": ("tshu3-pinn1", "鄰居"),
    "透早": ("thau3-tsa2", "早上"), "暗暝": ("am3-mi5", "晚上"),
    "暗時": ("am3-si5", "晚上"), "下晡": ("e7-poo1", "下午"),
    "這馬": ("tsit4-ma2", "現在"), "晾": ("lang7", "晾曬"),
    "曝": ("phak8", "曬"), "椅仔": ("i2-a2", "椅子"),
    "耍": ("sng2", "玩"), "泅": ("siu5", "游泳"),
    "淡薄仔": ("tam7-poh8-a2", "一點點"), "爽快": ("song2-khuai3", "舒服"),
    "鬥陣": ("tau3-tin7", "相處"), "隨便": ("sui5-pian7", "隨便"),
    "囥": ("khng3", "放"), "袂": ("bue7", "不會"),
    "毋通": ("m7-thang1", "不要"), "閣": ("koh4", "又、還"),
    "佮": ("kah4", "和"), "欲": ("beh4", "要"),
    "予": ("hoo7", "給、讓"), "佇": ("ti7", "在"),
    "啥人": ("siann2-lang5", "誰"), "佗": ("toh4", "哪裡"),
    "箍": ("khoo1", "塊（錢）"), "濟": ("tse7", "多"),
    "忝": ("thiam2", "累"), "傷": ("siunn1", "太、過分"),
    "闊": ("khuah4", "寬"), "遐": ("hia1", "那裡"),
    "吠": ("pui7", "叫（狗）"), "攏": ("long2", "都"),
    "逐家": ("tak8-ke1", "大家"), "逐工": ("tak8-kang1", "每天"),
    "逐改": ("tak8-kai2", "每次"), "規": ("kui1", "整個"),
    "身軀": ("sin1-khu1", "身體"), "歇睏": ("hioh4-khun3", "休息"),
    "厝": ("tshu3", "房子"), "燒": ("sio1", "熱"),
    "寒": ("kuann5", "冷"), "啉": ("lim1", "喝"),
    "食": ("tsiah8", "吃"), "睏": ("khun3", "睡"),
    "轉來": ("tng2-lai5", "回來"), "綴": ("tue3", "跟"),
    "莫": ("bok8", "不要"), "拍翻": ("phah4-huan1", "打翻"),
    "拍毋見": ("phah4 m7-kinn3", "弄丟"), "記得": ("ki3-tit4", "記得"),
    "細膩": ("se3-ji7", "小心"), "摔著": ("siap4--tioh8", "摔到"),
    "看覓": ("khuann3-mai7", "看看"), "落來": ("loh8-lai5", "下來"),
    "提": ("theh8", "拿"), "搬": ("puann1", "搬"),
    "巷仔": ("hang7-a2", "巷子"), "受潮": ("siu7-tiau5", "受潮"),
    "罐仔": ("kuan3-a2", "罐子"), "秧仔": ("ng1-a2", "秧苗"),
    "親像": ("tshin1-tshiunn7", "像"), "仝款": ("kang7-khuan2", "一樣"),
    "芳味": ("phang1-bi7", "香味"), "問": ("mng7", "問"),
    "遠": ("hng7", "遠"), "船": ("tsun5", "船"),
    "駛": ("sai2", "開（車、船）"), "擔": ("tann3", "攤子"),
    "物件": ("mih8-kiann7", "東西"), "關": ("kuainn1", "關"),
    "透": ("thau3", "大（風）"), "入來": ("jip8-lai5", "進來"),
    "趁": ("than3", "趁"), "歹": ("phai2", "不好、難"),
    "洗": ("se2", "洗"), "領": ("niann2", "件（衣服）"),
    "粒": ("liap8", "顆"), "蕊": ("lui2", "朵"),
    "幅": ("pak4", "幅"), "頁": ("iah8", "頁"),
    "拜拜": ("pai3-pai3", "拜拜"), "失去": ("sit4-khi3", "失去"),
    "揣無": ("tshue7 bo5", "找不到"), "目睭": ("bak8-tsiu1", "眼睛"),
    "樹葉": ("tshiu7-hioh8", "樹葉"), "配": ("phue3", "配"),
    "毋過": ("m7-koh4", "不過"), "客廳": ("kheh4-thiann1", "客廳"),
    "學問": ("hak8-bun7", "學問"), "開喙": ("khui1-tshui3", "開口"),
    "肥": ("pui5", "肥"), "照": ("tsiau3", "照"),
    "亂": ("luan7", "亂"), "山跤": ("suann1-kha1", "山腳下"),
    "貴": ("kui3", "貴"), "退火": ("the3-hue2", "退火"),
    "解渴": ("kai2-khuah4", "解渴"), "直": ("tit8", "直"),
    "到底": ("kau3 te2", "到底"), "力氣": ("lat8-khi3", "力氣"),
    "留": ("lau5", "留"), "厚": ("kau7", "厚"),
    "實在": ("sit8-tsai7", "實在"), "相信": ("siong1-sin3", "相信"),
    "操場": ("tshau1-tiunn5", "操場"), "走跳": ("tsau2-thiau3", "跑跳"),
    "有名": ("u7-mia5", "有名"), "農家": ("long5-ka1", "農家"),
    "幫手": ("pang1-tshiu2", "幫手"), "通": ("thang1", "可以"),
    "昏": ("hun1", "昏"), "抱": ("phoo7", "抱"),
    "一下": ("tsit8--e7", "一下"), "杯": ("pue1", "杯"),
    "桌頂": ("toh4-ting2", "桌上"), "公園": ("kong1-hng5", "公園"),
    "笑": ("tshio3", "笑"), "歡喜": ("huann1-hi2", "開心"),
    "輕": ("khin1", "輕"), "外口": ("gua7-khau2", "外面"),
    "鳥仔": ("tsiau2-a2", "鳥"), "包": ("pau1", "包"),
    "餅": ("piann2", "餅"), "開開": ("khui1-khui1", "開著"),
    "涼": ("liang5", "涼"), "稻仔": ("tiu7-a2", "稻子"),
    "豐收": ("hong1-siu1", "豐收"), "省": ("sing2", "省"),
    "用": ("iong7", "用"), "行路": ("kiann5-loo7", "走路"),
    "綴袂著": ("tue3 bue7-tioh8", "跟不上"), "手機": ("tshiu2-ki1", "手機"),
    "禮拜": ("le2-pai3", "星期"), "晴": ("tsing5", "晴"),
    "機會": ("ki1-hue7", "機會"), "成長": ("sing5-tng2", "成長"),
    "百分之": ("pah4-hun1-tsi1", "百分之"), "菜價": ("tshai3-ke3", "菜價"),
    "意境": ("i3-king2", "意境"), "墨": ("bak8", "墨"),
    "宣紙": ("suan1-tsua2", "宣紙"), "藝術": ("ge7-sut8", "藝術"),
    "生活": ("sing1-uat8", "生活"), "部分": ("poo7-hun7", "部分"),
    "心情": ("sim1-tsing5", "心情"), "音樂會": ("im1-gak8-hue7", "音樂會"),
    "美術": ("bi2-sut8", "美術"), "圖": ("too5", "圖"),
    "科學家": ("kho1-hak8-ka1", "科學家"), "發現": ("huat4-hian7", "發現"),
    "星": ("tshenn1", "星星"), "所在": ("soo2-tsai7", "地方"),
    "海洋": ("hai2-iunn5", "海洋"), "塑膠": ("sok4-ka1", "塑膠"),
    "減少": ("kiam2-tsio2", "減少"), "使用": ("su2-iong7", "使用"),
    "農民": ("long5-bin5", "農民"), "收成": ("siu1-sing5", "收成"),
    "考試": ("kho2-tshi3", "考試"), "油價": ("iu5-ke3", "油價"),
    "起價": ("khi2-ke3", "漲價"), "政府": ("tsing3-hu2", "政府"),
    "修": ("siu1", "修"), "方便": ("hong1-pian7", "方便"),
    "保暖": ("po2-luan2", "保暖"), "注意": ("tsu3-i3", "注意"),
    "夠": ("kau3", "夠"), "頭條": ("thau5-tiau5", "頭條"),
    "感謝": ("kam2-sia7", "感謝"), "收聽": ("siu1-thiann1", "收聽"),
    "仝": ("kang7", "相同"), "再會": ("tsai3-hue7", "再見"),
    "度": ("too7", "度"), "豬肉": ("ti1-bah4", "豬肉"),
    "舊年": ("ku7-ni5", "去年"), "一半": ("tsit8-puann3", "一半"),
    "起飛": ("khi2-pue1", "起飛"), "提早": ("the5-tsa2", "提早"),
    "機場": ("ki1-tiunn5", "機場"), "號碼": ("ho7-be2", "號碼"),
    "牢": ("tiau5", "牢"), "守": ("siu2", "守"),
    "規矩": ("kui1-ki2", "規矩"), "紅綠燈": ("ang5-lik8-ting1", "紅綠燈"),
    "學習": ("hak8-sip8", "學習"), "趣味": ("tshu3-bi7", "有趣"),
    "句": ("ku3", "句"), "醫學": ("i1-hak8", "醫學"),
    "雲": ("hun5", "雲"), "飛": ("pue1", "飛"),
    "送": ("sang3", "送"), "小弟": ("sio2-ti7", "弟弟"),
    "好看": ("ho2-khuann3", "好看"), "日子": ("jit8-tsi2", "日子"),
    "快活": ("khuai3-uat8", "快樂"), "忠心": ("tiong1-sim1", "忠心"),
    "顧": ("koo3", "顧"), "溪": ("khe1", "溪"),
    "手藝": ("tshiu2-ge7", "手藝"), "啥": ("siann2", "什麼"),
    "練習": ("lian7-sip8", "練習"), "小時": ("sio2-si5", "小時"),
    "光": ("kng1", "亮"), "耐心": ("nai7-sim1", "耐心"),
    "合": ("hap8", "合身"), "罐": ("kuan3", "罐"),
    "汁": ("tsiap4", "汁"), "插": ("tshap4", "插"),
    "頭殼": ("thau5-khak4", "頭"), "毒": ("tok8", "毒"),
    "角": ("kak4", "角"), "國": ("kok4", "國家"),
    "毛筆": ("mo5-pit4", "毛筆"), "實": ("sit8", "實話"),
    "吵": ("tshau2", "吵"), "病人": ("penn7-lang5", "病人"),
    "生菜": ("senn1-tshai3", "生菜"), "青": ("tshenn1", "青綠"),
    "人情": ("jin5-tsing5", "人情"), "世事": ("se3-su7", "世事"),
    "今仔日": ("kin1-a2-jit8", "今天"), "明仔載": ("bin5-a2-tsai3", "明天"),
    "昨昏": ("tsa1-hng1", "昨天"), "囡仔": ("gin2-a2", "小孩"),
    "阿爸": ("a1-pah4", "爸爸"), "阿母": ("a1-bu2", "媽媽"),
    "阿公": ("a1-kong1", "爺爺"), "阿媽": ("a1-ma2", "奶奶"),
    "阮": ("gun2", "我們"), "𪜶兜": ("in1 tau1", "他們家"),
    "兜": ("tau1", "家"), "欲去": ("beh4 khi3", "要去"),
    "病院": ("pinn7-inn7", "醫院"), "喉嚨": ("au5-lang5", "喉嚨"),
    "散步": ("san3-poo7", "散步"), "掃": ("sau3", "掃"),
    "清氣": ("tshing1-khi3", "乾淨"), "收": ("siu1", "收"),
    "煮": ("tsu2", "煮"), "風": ("hong1", "風"),
    "雙": ("siang1", "雙"), "鞋": ("ue5", "鞋"),
    "穿": ("tshing7", "穿"), "破": ("phua3", "破"),
    "孫仔": ("sun1-a2", "孫子"), "點": ("tiam2", "點"),
    "半": ("puann3", "半"), "貓仔": ("niau1-a2", "貓"),
    "乖": ("kuai1", "乖"), "咖啡": ("ka1-pi1", "咖啡"),
    "抑是": ("ah8-si7", "還是"), "茶": ("te5", "茶"),
    "路": ("loo7", "路"), "車": ("tshia1", "車"),
    "過路": ("kue3-loo7", "過馬路"), "清楚": ("tshing1-tsho2", "清楚"),
    "兄": ("hiann1", "哥哥"), "做工課": ("tso3 kang1-khue3", "工作"),
    "過年": ("kue3-ni5", "過年"), "才": ("tsiah4", "才"),
    "月娘": ("gueh8-niu5", "月亮"), "圓": ("inn5", "圓"),
    "咱": ("lan2", "我們"), "來去": ("lai5-khi3", "去"),
    "行行": ("kiann5-kiann5", "走走"), "哭": ("khau3", "哭"),
    "可能": ("kho2-ling5", "可能"), "緊": ("kin2", "快"),
    "奶": ("ling1", "奶"), "間": ("king1", "間"),
    "起": ("khi2", "蓋"), "種": ("tsing3", "種"),
    "花": ("hue1", "花"), "朋友": ("ping5-iu2", "朋友"),
    "衫褲": ("siann1-khoo3", "衣服"), "日頭": ("jit8-thau5", "太陽"),
    "跤": ("kha1", "腳下"), "病": ("pinn7", "生病"),
    "工": ("kang1", "天"), "天頂": ("thinn1-ting2", "天上"),
    "白": ("peh8", "白"), "棉花": ("mi5-hue1", "棉花"),
    "碗": ("uann2", "碗"), "飯": ("png7", "飯"),
    "湯": ("thng1", "湯"), "飽": ("pa2", "飽"),
    "羊仔": ("iunn5-a2", "羊"), "山頂": ("suann1-ting2", "山上"),
    "草": ("tshau2", "草"), "狗仔": ("kau2-a2", "狗"),
    "邊仔": ("pinn1-a2", "旁邊"), "顧": ("koo3", "看顧"),
    "想": ("siunn7", "想"), "海邊": ("hai2-pinn1", "海邊"),
    "吹": ("tshue1", "吹"), "海風": ("hai2-hong1", "海風"),
    "驚": ("kiann1", "嚇"), "汗": ("kuann7", "汗"),
    "坐落來": ("tse7-loh8-lai5", "坐下來"), "親情": ("tshin1-tsiann5", "親戚"),
    "黃": ("ng5", "黃"), "先生": ("sian1-sinn1", "先生"),
    "基隆": ("ke1-lang5", "基隆"), "路邊擔": ("loo7-pinn1-tann3", "路邊攤"),
    "衛生": ("ue7-sing1", "衛生"), "門": ("mng5", "門"),
    "關起來": ("kuainn1--khi2-lai5", "關起來"), "駛入去": ("sai2 jip8-khi3", "開進去"),
    "冷": ("ling2", "冷"), "歹啉": ("phai2 lim1", "難喝"),
    "開": ("khui1", "開"), "去佗": ("khi3 toh4", "去哪裡"),
    "講": ("kong2", "說"), "看著": ("khuann3--tioh8", "看到"),
    "隻": ("tsiah4", "隻"), "慢慢仔": ("ban7-ban7-a2", "慢慢地"),
    "田": ("tshân5", "田"), "水": ("tsui2", "水"),
    "清": ("tshing1", "清"), "會曉": ("e7-hiau2", "會"),
    "做粿": ("tso3 kue2", "做粿"), "短": ("te2", "短"),
    "長": ("tng5", "長"), "拖": ("thua1", "拖"),
    "雞仔": ("ke1-a2", "雞"), "生": ("sinn1", "生"),
    "卵": ("nng7", "蛋"), "鴨仔": ("ah4-a2", "鴨"),
    "糖": ("thng5", "糖"), "內": ("lai7", "裡面"),
    "巷仔內": ("hang7-a2 lai7", "巷子裡"), "清靜": ("tshing1-tsing7", "安靜"),
    "買": ("be2", "買"), "大領": ("tua7 niann2", "大件"),
    "變化": ("pian3-hua3", "變化"), "早暗": ("tsa2-am3", "早晚"),
    "加": ("ke1", "加"), "聲音": ("siann1-im1", "聲音"),
    "好聽": ("ho2 thiann1", "好聽"), "唱歌": ("tshiunn3-kua1", "唱歌"),
}

TONE_MARKS = {1: "", 2: "́", 3: "̀", 4: "̍", 5: "̂", 7: "̄", 8: "̍"}


def _mark_syllable(base, tone):
    if tone == 0:
        return base
    mark = TONE_MARKS[tone]
    if not mark:
        return base
    # syllabic nasals (m, ng, mng, png, thng...): mark the nasal letter
    if not any(v in base for v in "aeiou"):
        if base.endswith("ng"):
            idx = len(base) - 2
            return base[: idx + 1] + mark + base[idx + 1 :]
        if base.endswith("m"):
            return base + mark
        return base
    # choose main vowel: a > o > e > (iu->u, ui->i) > i/u
    vowel_idx = None
    for v in ("a", "o", "e"):
        if v in base:
            vowel_idx = base.index(v)
            break
    if vowel_idx is None:
        if "iu" in base:
            vowel_idx = base.index("u")
        elif "ui" in base:
            vowel_idx = base.index("i")
        elif "i" in base:
            vowel_idx = base.index("i")
        elif "u" in base:
            vowel_idx = base.index("u")
    if vowel_idx is None:
        return base
    return base[: vowel_idx + 1] + mark + base[vowel_idx + 1 :]


def tl_diacritic(numeric):
    out = []
    for token in numeric.split():
        punct = ""
        while token and token[-1] in ",.?":
            punct = token[-1] + punct
            token = token[:-1]
        parts = token.split("--")
        rendered = []
        for pi, part in enumerate(parts):
            syls = []
            for s in part.split("-"):
                m = re.match(r"^(.+?)(\d)$", s)
                syls.append(_mark_syllable(m.group(1), int(m.group(2))))
            rendered.append("-".join(syls))
        out.append("--".join(rendered) + punct)
    return " ".join(out)


def hard_notes(hanji):
    found = []
    used = [False] * len(hanji)
    seen = set()
    for word in sorted(HARD_WORDS, key=len, reverse=True):
        start = 0
        while True:
            i = hanji.find(word, start)
            if i < 0:
                break
            if not any(used[i : i + len(word)]):
                for j in range(i, i + len(word)):
                    used[j] = True
                if word not in seen:
                    seen.add(word)
                    tl, meaning = HARD_WORDS[word]
                    found.append((i, f"{word} {tl_diacritic(tl)}（{meaning}）"))
            start = i + len(word)
    return "、".join(t for _, t in sorted(found))


def parse_syllables(tl):
    """Return list of dicts: base, tone, neutral, phrase_final."""
    syls = []
    for token in tl.split():
        phrase_break = token.endswith((",", ".", "?", "、"))
        token = token.rstrip(",.?、")
        parts = token.split("--")
        for pi, part in enumerate(parts):
            for s in part.split("-"):
                if not s:
                    continue
                m = re.match(r"^(.+?)(\d)$", s)
                base, tone = m.group(1), int(m.group(2))
                syls.append({
                    "base": base, "tone": tone,
                    "neutral": pi > 0, "phrase_final": False,
                })
        if phrase_break and syls:
            syls[-1]["phrase_final"] = True
    if syls:
        syls[-1]["phrase_final"] = True
    return syls


def sandhi_tone(syl):
    t, base = syl["tone"], syl["base"]
    if t in (4, 8):
        is_h = base.endswith("h")
        if t == 4:
            return 2 if is_h else 8
        return 3 if is_h else 4
    return SANDHI[t]


def surface(syls):
    out = []
    for i, s in enumerate(syls):
        if s["neutral"]:
            out.append(f"--{s['base']}0" if i == 0 or not syls[i-1]["neutral"] else f"{s['base']}0")
            continue
        nxt_neutral = i + 1 < len(syls) and syls[i + 1]["neutral"]
        if s["phrase_final"] or nxt_neutral:
            out.append(f"{s['base']}{s['tone']}")
        else:
            out.append(f"{s['base']}{sandhi_tone(s)}")
    return " ".join(out)


def coverage(all_syls):
    c = Counter()
    for syls in all_syls:
        for i, s in enumerate(syls):
            base, t = s["base"], s["tone"]
            c[f"tone{t}"] += 1
            if base.endswith(("p", "t", "k", "h")) and t in (4, 8):
                pos = "final" if s["phrase_final"] else "medial"
                c[f"coda-{base[-1]}-{pos}"] += 1
            for nv in ("ann", "inn", "onn", "enn", "iunn", "uann", "iann"):
                if nv in base:
                    c[f"nasal-{nv}"] += 1
            if base in ("m", "ng") or base.startswith("mng"):
                c["syllabic-nasal"] += 1
            if base[0] in "bgj" and not base.startswith(("ng",)):
                c[f"voiced-{base[0]}"] += 1
            if re.match(r"^[ptk]*o\d?$", base) or base.endswith("o"):
                c["vowel-o"] += 1
            if "oo" in base:
                c["vowel-oo"] += 1
            if s["neutral"]:
                c["neutral-tone"] += 1
            if base == "a" and t == 2 and i > 0:
                c["a-suffix"] += 1
            nxt_neutral = i + 1 < len(syls) and syls[i + 1]["neutral"]
            if not s["phrase_final"] and not s["neutral"] and not nxt_neutral:
                c[f"sandhi-{t}->{sandhi_tone(s)}"] += 1
    return c


def main():
    assert len(TRANSLATIONS) == len(SENTENCES), f"{len(TRANSLATIONS)} vs {len(SENTENCES)}"
    parsed = [(cat, hj, tl, parse_syllables(tl), tr)
              for (cat, hj, tl), tr in zip(SENTENCES, TRANSLATIONS)]
    cov = coverage([p[3] for p in parsed])
    total_syl = sum(len(p[3]) for p in parsed)
    est_sec = total_syl / 3.2  # ~3.2 syllables/sec natural Hokkien speech

    md = []
    md.append("# 台語錄音句子清單（爸爸播客閩南語聲音訓練）\n")
    md.append("## 錄音方式\n")
    md.append("- 錄音唸**台語那句**（粗體漢字），整句自然唸，**不要一個字一個字唸**；照你平常講台語的口氣唸就好，變調會自然發生。")
    md.append("- 「華語」那行是輔助看懂意思的，**不要唸華語**；「難字」那行是看不懂的字詞註解（台羅拼音＋華語意思），看注就知道唸哪個詞。")
    md.append("- 安靜的房間、手機錄音即可，手機離喙約一個手掌距離。")
    md.append("- 一句唸完停一秒再唸下一句；唸錯就停一下、重唸該句，不用重頭來。")
    md.append("- 可以分幾次錄（建議一次錄一類），錄好的檔案直接傳到這個聊天室。")
    md.append(f"- 全清單 {len(parsed)} 句、約 {total_syl} 音節，純語音約 {est_sec/60:.0f} 分鐘；加上停頓，錄音時間約 20 分鐘上下，可以分幾次錄。")
    md.append("- 這是第一批：先錄這批訓練第一版，之後依實測缺口再補第二批針對性句子。\n")

    txt = []
    txt.append("台語錄音句子清單（爸爸播客閩南語聲音訓練）")
    txt.append("錄音唸台語那句，整句自然唸，不要一字一字唸。")
    txt.append("「華語」是輔助看懂意思的，不要唸華語；看不懂的字看「難字」註解。")
    txt.append("唸錯停一下、重唸該句即可。\n")

    cat_txt = {}
    n = 0
    for cat in "ABCDEFG":
        md.append(f"## {cat}．{CAT_NAMES[cat]}\n")
        txt.append(f"== {cat}．{CAT_NAMES[cat]} ==")
        cat_lines = []
        cat_start = n + 1
        for c, hj, tl, syls, tr in parsed:
            if c != cat:
                continue
            n += 1
            notes = hard_notes(hj)
            md.append(f"{n}. **{hj}**")
            md.append(f"   - 華語：{tr}")
            if notes:
                md.append(f"   - 難字：{notes}")
            md.append(f"   - 台羅：{tl_diacritic(tl)}")
            md.append(f"   - 台羅數字調（訓練對齊用）：{tl}")
            md.append(f"   - 變調後：{surface(syls)}")
            for sink in (txt, cat_lines):
                sink.append(f"{n}. {hj}")
                sink.append(f"   華語：{tr}")
                if notes:
                    sink.append(f"   難字：{notes}")
                sink.append(f"   台羅：{tl_diacritic(tl)}")
        md.append("")
        txt.append("")
        header = [
            f"台語錄音清單 {cat} 類：{CAT_NAMES[cat]}（第 {cat_start}–{n} 句，共 {n - cat_start + 1} 句）",
            "錄音唸台語那句，整句自然唸，不要一字一字唸。",
            "「華語」是輔助看懂意思的，不要唸華語；看不懂的字看「難字」註解。",
            f"錄完把音檔傳到「爸爸的播客」聊天室，並寫「{cat} 類」即可。\n",
        ]
        cat_txt[cat] = header + cat_lines

    md.append("## 覆蓋統計（給訓練用，不用看）\n")
    for k in sorted(cov):
        md.append(f"- {k}: {cov[k]}")

    with open("output/hokkien-recording-list.md", "w", encoding="utf-8") as f:
        f.write("\n".join(md))
    with open("output/hokkien-recording-list.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(txt))
    import os
    os.makedirs("output/recording-by-category", exist_ok=True)
    for cat, lines in cat_txt.items():
        with open(f"output/recording-by-category/hokkien-recording-{cat}.txt", "w", encoding="utf-8") as f:
            f.write("\n".join(lines))

    print(f"sentences={len(parsed)} syllables={total_syl} est_min={est_sec/60:.1f}")
    for k in sorted(cov):
        print(f"{k}: {cov[k]}")


if __name__ == "__main__":
    main()
