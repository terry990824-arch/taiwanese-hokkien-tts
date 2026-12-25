# -*- coding: utf-8 -*-
"""Build hanzi->TL(citation, number tones) dictionary from MOE kautian.ods.

Rules (documented in docs/dictionary-license.md):
- 詞目 rows: 【白】(colloquial) beats unmarked beats 【文】(literary) for the
  primary spoken reading; others kept as alternates. 詞目類型 in
  {單字不成詞者, 附錄} never primary.
- 又唸作/俗唸作 -> alternates. 合音唸作 -> contractions.
- 漢字羅馬字對應: char readings + '--' light-tone forms.
- char_primary: most frequent char<->syllable alignment over word entries
  (白-preferred primaries), used for single-char fallback.
- FUNCTION_OVERRIDES: spoken function-word readings where MOE's headword
  reading is literary/lexical (each entry justified in docs).
"""
import zipfile, xml.etree.ElementTree as ET, json, re, sys
from collections import Counter, defaultdict
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parent.parent / 'frontend'))
from taigi_frontend.tl import parse_syllable_diacritic

ODS = sys.argv[1] if len(sys.argv) > 1 else "kautian.ods"  # 教育部辭典原始檔，請自行下載
NS = {'table':'urn:oasis:names:tc:opendocument:xmlns:table:1.0','text':'urn:oasis:names:tc:opendocument:xmlns:text:1.0'}
SKIP_TYPES = {'單字不成詞者','附錄'}
# char -> (base,tone): spoken function readings (see docs/dictionary-license.md)
FUNCTION_OVERRIDES = {
    '的': ('e',5),    # possessive ê; MOE headword tik is literary
    '欲': ('beh',4),  # modal beh; MOE headword io̍k literary
    '袂': ('be',7),   # bē cannot
    '會': ('e',7),    # modal ē; huē kept inside words (機會 etc.)
    '佮': ('kah',4),  # and/with
    '予': ('hoo',7),  # hōo give/to
    '共': ('ka',7),   # kā (object marker); kióng kept inside words
    '甲': ('kah',4),  # kah to/until (degree)
    '著': ('tioh',8), # tio̍h should/resultative
    '咧': ('leh',4),  # progressive leh (teh variant kept as alt)
    '仔': ('a',2),    # diminutive suffix á
    '一': ('tsit',8), # spoken numeral tsit; it kept inside literary words
    '台': ('tai',5),  # from 臺 Tâi (MOE headword is 臺灣)
    '攏': ('long',2), # lóng all (adverb)
    '就': ('to',7),   # tō then (adverb); tsiū kept in words
    '莫': ('mai',3),  # mài don't
    '三': ('sann',1), # spoken sann; sam kept in literary words
    '才': ('tsiah',4),# tsiah just
    '嘛': ('ma',7),   # mā also
    '傷': ('siunn',1),# siunn too (degree)
    '提': ('theh',8), # the̍h take
    '乎': ('honnh',4),# honnh particle (light in frontend)
    '喔': ('ooh',4),  # ooh particle (light in frontend)
    '兩': ('nng',7),  # nn̄g two
    '上': ('siong',7),# siōng most; tsiūnn kept in verb words
    '啥': ('siannh',4),# siánnh what
    '啊': ('ah',4),   # ah particle (light in frontend)
    '都': ('to',1),   # to all (adverb)
    '離': ('li',5),   # lī leave/distance
    '咧': ('teh',4),  # progressive teh; phrase-final -> leh light (frontend rule)
    '啦': ('lah',4),  # lah particle (light in frontend)
    '他': ('i',1),    # standalone pronoun i (repair 2026-12-17; MOE lists 他 as non-word thann)
}


MANUAL_WORDS = {  # place names absent from MOE headwords; standard readings
    '台灣': [('tai',5,False),('uan',5,False)], '臺灣': [('tai',5,False),('uan',5,False)],
    '台北': [('tai',5,False),('pak',4,False)], '臺北': [('tai',5,False),('pak',4,False)],
    '台中': [('tai',5,False),('tiong',1,False)], '臺中': [('tai',5,False),('tiong',1,False)],
    '台南': [('tai',5,False),('lam',5,False)], '臺南': [('tai',5,False),('lam',5,False)],
    '高雄': [('ko',1,False),('hiong',5,False)], '桃園': [('tho',5,False),('hng',5,False)],
    '新竹': [('sin',1,False),('tik',4,False)], '宜蘭': [('gi',5,False),('lan',5,False)],
    '花蓮': [('hua',1,False),('lian',5,False)], '台東': [('tai',5,False),('tang',1,False)],
    '基隆': [('ke',1,False),('lang',5,False)],
    '用佇': [('ing',7,False),('ti',7,False)],  # ing-tī used-at
    # repair 2026-12-17 (independent rules, see frontend MANUAL_WORDS):
    '阿嬤': [('a',1,False),('ma',2,False)],  # variant graph of 阿媽
    '生理': [('seng',1,False),('li',2,False)],  # colloquial seng-lí (MOE writes sing-lí; project-lead ladder attests seng)
    '星期': [('sing',1,False),('ki',5,False)],  # sing-kî; MOE headword is 禮拜
    '峰會': [('hong',1,False),('hue',7,False)], '記者會': [('ki',3,False),('tsia',2,False),('hue',7,False)],
    '說明會': [('sueh',4,False),('bing',5,False),('hue',7,False)], '座談會': [('tso',7,False),('tam',5,False),('hue',7,False)],
    '研討會': [('gian',2,False),('tho',2,False),('hue',7,False)], '展覽會': [('tian',2,False),('lam',2,False),('hue',7,False)],
    '晚會': [('buan',2,False),('hue',7,False)], '音樂會': [('im',1,False),('gak',8,False),('hue',7,False)],
    '演唱會': [('ian',2,False),('tshiunn',3,False),('hue',7,False)], '理事會': [('li',2,False),('su',7,False),('hue',7,False)],
    '董事會': [('tong',2,False),('su',7,False),('hue',7,False)], '校友會': [('hau',7,False),('iu',2,False),('hue',7,False)],
    '家長會': [('ka',1,False),('tiunn',2,False),('hue',7,False)], '讀書會': [('thak',8,False),('su',1,False),('hue',7,False)],
    '全會': [('tsuan',5,False),('hue',7,False)], '領會': [('nia',2,False),('hue',7,False)],
}

def load_sheet(root, name):
    for tbl in root.iter('{%s}table' % NS['table']):
        if tbl.get('{%s}name' % NS['table']) != name: continue
        rows = []
        for r in tbl.iter('{%s}table-row' % NS['table']):
            cells = []
            for c in r.findall('{%s}table-cell' % NS['table']):
                rep = int(c.get('{%s}number-columns-repeated' % NS['table'], 1))
                txt = ''.join(t.text or '' for t in c.iter('{%s}p' % NS['text']))
                cells.extend([txt]*rep)
            if any(cells): rows.append(cells)
        return rows
    return []

def clean_hanzi(h):
    h = re.sub(r'【[^】]*】', '', h); h = re.sub(r'\([^)]*\)', '', h)
    return h.strip()

def rom_rank(rom):
    if '【白】' in rom: return 0
    if '【文】' in rom: return 2
    return 1

def rom_to_syllables(rom):
    rom = re.sub(r'【[^】]*】', '', rom).split('/')[0].strip()
    sylls = []
    for word in rom.split():
        parts = word.split('--')
        for pi, part in enumerate(parts):
            for s in part.split('-'):
                s = s.strip('.,?!;:。，？！；：')
                if not s: continue
                base, tone = parse_syllable_diacritic(s)
                sylls.append((base, tone, pi > 0))  # light flag kept; tone stays citation
    return sylls

def main():
    z = zipfile.ZipFile(ODS); root = ET.fromstring(z.read('content.xml'))
    cand = defaultdict(list)  # hanzi -> [(rank, sylls)]
    contractions = {}
    for row in load_sheet(root, '詞目')[1:]:
        if len(row) < 4: continue
        typ, hanzi, rom = row[1], clean_hanzi(row[2]), row[3]
        if not hanzi or not rom or typ in SKIP_TYPES: continue
        sylls = rom_to_syllables(rom)
        if sylls: cand[hanzi].append((rom_rank(rom), sylls))
    words, word_alts = {}, {}
    for hanzi, lst in cand.items():
        lst.sort(key=lambda x: x[0])
        words[hanzi] = lst[0][1]
        alts = [s for _, s in lst[1:] if s != lst[0][1]]
        if alts: word_alts[hanzi] = alts
    for sheet in ('又唸作','俗唸作'):
        for row in load_sheet(root, sheet)[1:]:
            if len(row) < 3: continue
            hanzi, rom = clean_hanzi(row[1]), row[2]
            if hanzi and rom: word_alts.setdefault(hanzi, []).append(rom_to_syllables(rom))
    for row in load_sheet(root, '合音唸作')[1:]:
        if len(row) < 3: continue
        hanzi, rom = clean_hanzi(row[1]), row[2]
        sylls = rom_to_syllables(rom)
        if hanzi and sylls:
            contractions[hanzi] = sylls; words.setdefault(hanzi, sylls)
    for k,v in MANUAL_WORDS.items(): words.setdefault(k, v)

    char_counter = defaultdict(Counter)
    for hanzi, sylls in words.items():
        if len(hanzi) == len(sylls):
            for ch, s in zip(hanzi, sylls):
                if not s[2]: char_counter[ch][s[:2]] += 1  # light syllables never primary
    light_chars = {}
    for row in load_sheet(root, '漢字羅馬字對應')[1:]:
        if len(row) < 2: continue
        hanzi, rom = row[0], row[1]
        if hanzi.startswith('--') and len(hanzi) == 3:
            sylls = rom_to_syllables(rom)
            if sylls: light_chars[hanzi[2]] = sylls[0][:2]
        elif len(hanzi) == 1:
            sylls = rom_to_syllables(rom)
            if sylls: char_counter[hanzi][sylls[0][:2]] += 1
    char_primary = {ch: list(cnt.most_common(1)[0][0]) for ch, cnt in char_counter.items()}
    for ch, bt in FUNCTION_OVERRIDES.items(): char_primary[ch] = list(bt)
    char_alts = {ch: [list(k) for k,_ in cnt.most_common()[1:4]] for ch,cnt in char_counter.items() if len(cnt)>1}
    out = {'words': {k:[list(s) for s in v] for k,v in words.items()},
           'word_alts': {k:[[list(s) for s in v] for v in vs] for k,vs in word_alts.items()},
           'contractions': {k:[list(s) for s in v] for k,v in contractions.items()},
           'char_primary': char_primary, 'char_alts': char_alts,
           'light_chars': {k:list(v) for k,v in light_chars.items()}}
    import os; os.makedirs('data', exist_ok=True)
    json.dump(out, open('data/dict.json','w'), ensure_ascii=False)
    print(f"words={len(words)} contractions={len(contractions)} chars={len(char_primary)} light={len(light_chars)}")
    for w in ['台灣','學校','囡仔','我','好','有','行','一','人']:
        print(w, words.get(w), char_primary.get(w))

if __name__ == '__main__': main()
