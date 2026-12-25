# -*- coding: utf-8 -*-
"""Taigi (Taiwanese Hokkien) frontend for GPT-SoVITS.

Entries:
  text_to_phones(text, ...)          Hanzi entry (dictionary segmentation)
  tl_to_phones(tl_text, hanzi=None)  TL diacritic entry (Suisiann path)
Both return dict(phones, word2ph, norm_text, syllables, unk_count)
satisfying len(norm_text)==len(word2ph) and sum(word2ph)==len(phones).

norm_text definition:
  - Hanzi entry: the input text with whitespace removed; punctuation kept
    (each punctuation char maps to one SP phone). Digits are read digit by
    digit in Hokkien. Unknown hanzi -> UNK phone (counted).
  - TL entry: if hanzi is given and its non-punctuation char count equals
    the syllable count, norm_text is that hanzi string (punctuation from
    the TL text appended at phrase ends as SP). Otherwise norm_text is
    one placeholder char '音' per syllable (documented fallback; the
    production Suisiann path always supplies hanzi).
"""
import json, math, os, re
from .sandhi import Syl, apply_sandhi
from .phones import syllable_phones, EXTRA_FINALS
from .tl import parse_tl_text, poj_map_base

FRONTEND_VERSION = '2026-12-17-eng1'

# ---- corpus model (repair 2026-12-15): lexicon + bigram segmentation +
# char-context reading choice, trained on MOE/Suisiann train split.
# Tunable knobs (dev-tuned; see README): BIGRAM_ALPHA, DICT_PSEUDO, CTX weights.
BIGRAM_ALPHA = float(os.environ.get('FE_BIGRAM_ALPHA', '32.0'))
DICT_PSEUDO = float(os.environ.get('FE_DICT_PSEUDO', '4.0'))
CONTRACTION_PSEUDO = float(os.environ.get('FE_CONTRACTION_PSEUDO', '0.02'))
CTX_W3 = float(os.environ.get('FE_CTX_W3', '1.0'))
CTX_WL = float(os.environ.get('FE_CTX_WL', '0.6'))
CTX_WR = float(os.environ.get('FE_CTX_WR', '0.6'))
CTX_WU = float(os.environ.get('FE_CTX_WU', '0.3'))
VAR_CTX_W = float(os.environ.get('FE_VAR_CTX_W', '3.0'))

_MODEL = None
def load_model():
    global _MODEL
    if _MODEL is None:
        path = os.path.join(os.path.dirname(__file__), '..', 'model.json')
        _MODEL = json.load(open(path, encoding='utf-8')) if os.path.exists(path) else {}
        if _MODEL:
            _MODEL['_word_total'] = _MODEL.get('word_total', {})
            _MODEL['_N'] = sum(_MODEL['_word_total'].values())
            _MODEL['_V'] = len(_MODEL['_word_total'])
    return _MODEL

def _parse_reading_key(rk):
    light = rk.endswith('L')
    if light: rk = rk[:-1]
    return rk[:-1], int(rk[-1]), light

def _parse_seq_key(sk):
    return [_parse_reading_key(p) for p in sk.split('|')]

def _ctx_scores(model, p, c, n):
    """Context-model log scores per candidate reading key for char c."""
    uni = model.get('uni', {}).get(c)
    if not uni:
        return {}
    cands = set(uni)
    tables = []
    for key, w, tname in ((f"{p}\x01{c}\x01{n}", CTX_W3, 'ctx3'),
                          (f"{p}\x01{c}", CTX_WL, 'ctxL'),
                          (f"{c}\x01{n}", CTX_WR, 'ctxR')):
        tables.append((model.get(tname, {}).get(key, {}), w))
    tables.append((uni, CTX_WU))
    scores = {}
    for rk in cands:
        score = 0.0
        for table, w in tables:
            tot = sum(table.values())
            score += w * math.log((table.get(rk, 0) + 0.1) / (tot + 0.1 * len(cands)))
        scores[rk] = score
    return scores

def _ctx_best_reading(model, p, c, n, fallback):
    """Pick reading for char c given neighbours p/n (phrase-local, ^ $ markers)."""
    scores = _ctx_scores(model, p, c, n)
    if not scores:
        return fallback
    return _parse_reading_key(max(scores, key=scores.get))

CTX_OVERRIDE_MARGIN = float(os.environ.get('FE_CTX_MARGIN', '99999'))  # ctx override stage disabled: dev ablation showed net harm (perceptron already uses same context evidence)

# ---- perceptron reading model (repair v3) ----
PERC_MARGIN = float(os.environ.get('FE_PERC_MARGIN', '10.0'))
_PERC = None
def load_perceptron():
    global _PERC
    if _PERC is None:
        path = os.path.join(os.path.dirname(__file__), '..', 'perceptron.json')
        if os.path.exists(path):
            import zlib
            raw = json.load(open(path, encoding='utf-8'))
            _PERC = {'weights': {lab: {int(f): w for f, w in d.items()} for lab, d in raw['weights'].items()},
                     'candidates': raw['candidates'], 'hash_bits': raw['hash_bits']}
            _PERC['_mask'] = (1 << raw['hash_bits']) - 1
            _PERC['_crc'] = zlib.crc32
        else:
            _PERC = {}
    return _PERC

def _perc_override(run, seg):
    """Perceptron reading override: replace reading when perceptron score for
    its best candidate beats the current reading's score by PERC_MARGIN."""
    perc = load_perceptron()
    if not perc:
        return
    import sys as _sys
    _root = os.path.join(os.path.dirname(__file__), '..')
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    from features import run_features
    feats, dp_reading = run_features(run, seg)
    weights = perc['weights']; cands_map = perc['candidates']
    mask = perc['_mask']; crc = perc['_crc']
    flat = []
    ci = 0
    for si, (w, sylls, is_unk) in enumerate(seg):
        if sylls and len(sylls) == len(w):
            for j in range(len(w)):
                flat.append((si, j, ci + j))
        ci += len(w)
    for si, j, cidx in flat:
        c = run[cidx]
        cand = cands_map.get(c)
        if not cand:
            continue
        fh = [crc(f.encode('utf-8')) & mask for f in feats[cidx]]
        best_lab, best_s = None, None
        cur_lab = dp_reading[cidx]
        cur_s = None
        for lab in cand:
            wts = weights.get(lab, {})
            s = sum(wts.get(f, 0.0) for f in fh)
            if lab == cur_lab:
                cur_s = s
            if best_s is None or s > best_s:
                best_s, best_lab = s, lab
        if best_lab is None or best_lab == cur_lab:
            continue
        if cur_s is None:
            cur_s = -1e9
        margin = PERC_MARGIN
        cur_syl = seg[si][1][j]
        if len(cur_syl) > 3 and cur_syl[3] == 'lex':
            margin += float(os.environ.get('FE_PERC_LEX_BONUS', '0.0'))
        if len(cur_syl) > 3 and cur_syl[3] == 'dict' and len(seg[si][0]) > 1:
            margin += float(os.environ.get('FE_PERC_DICT_BONUS', '16.0'))
        bb, bt, bl = _parse_reading_key(best_lab)
        if bb == cur_syl[0] and bl != cur_syl[2]:
            margin -= float(os.environ.get('FE_PERC_LIGHT_RELIEF', '0.0'))
        if best_s - cur_s > margin:
            seg[si][1][j] = (bb, bt, bl, 'ctx')

def _reading_key(base, tone, light):
    return f"{base}{tone}{'L' if light else ''}"

def _ctx_override(model, run, seg):
    """Strong-evidence context override: replace a syllable's reading when the
    char-context model (trained on train split) strongly disagrees.
    seg: list of (word, [(base,tone,light,src)], is_unk) covering run 1-1
    (contraction words with fewer syllables are left untouched)."""
    flat = []  # (seg_idx, syl_idx, char_idx)
    ci = 0
    for si, (w, sylls, is_unk) in enumerate(seg):
        if sylls and len(sylls) == len(w):
            for j in range(len(w)):
                flat.append((si, j, ci + j))
        ci += len(w)
    n = len(run)
    for si, j, cidx in flat:
        p = run[cidx-1] if cidx > 0 else '^'
        nx = run[cidx+1] if cidx + 1 < n else '$'
        c = run[cidx]
        scores = _ctx_scores(model, p, c, nx)
        if not scores:
            continue
        w, sylls, _ = seg[si]
        cur = sylls[j]
        cur_key = _reading_key(cur[0], cur[1], cur[2])
        best_key = max(scores, key=scores.get)
        if best_key == cur_key:
            continue
        cur_score = scores.get(cur_key, -20.0)
        if scores[best_key] - cur_score > CTX_OVERRIDE_MARGIN:
            b, t, l = _parse_reading_key(best_key)
            sylls[j] = (b, t, l, 'ctx')

def _word_variant(model, word, prev_c, next_c):
    """Most likely syllable sequence for a lexicon word given neighbour chars."""
    variants = model['lexicon'][word]
    if len(variants) == 1:
        return _parse_seq_key(next(iter(variants)))
    cp = model.get('word_ctx_prev', {}).get(f"{word}\x01{prev_c}", {})
    cn = model.get('word_ctx_next', {}).get(f"{word}\x01{next_c}", {})
    best, best_score = None, None
    for sk, cnt in variants.items():
        score = cnt + VAR_CTX_W * (cp.get(sk, 0) + cn.get(sk, 0))
        if best_score is None or score > best_score:
            best, best_score = sk, score
    return _parse_seq_key(best)

_DICT = None
PUNCT = set('。，、；：！？…·「」『』（）()《》〈〉,.!?;:"\'')
PHRASE_PUNCT = set('。，、；：！？…,.!?;:')
DIGITS = {'0':('ling',5),'1':('tsit',8),'2':('ji',7),'3':('sann',1),'4':('si',3),
          '5':('go',7),'6':('lak',8),'7':('tshit',4),'8':('peh',4),'9':('kau',2)}
MAX_WORD = 8

# ---- repair 2026-12-17: manual overrides + numeral normalization ----
# Provenance: MANUAL_WORDS/MANUAL_CHARS are independently written reading
# rules (general TL phonology / orthographic variants), NOT copied from the
# CC BY-ND MOE dictionary data (data/dict.json is untouched):
#  - 阿嬤 is a variant graph of 阿媽 (a-má); dict lacks the word and 嬤
#    fallback bó produced a-bó (probe-8 defect, both models).
#  - 生理 seng-lí: colloquial reading attested in the project lead's 2026-12-16 ladder
#    sentence and CV transcripts (seng x8); MOE kautian writes sing-lí
#    (its orthography never uses the eng final). Flagged for project-lead confirmation.
#  - 他 standalone pronoun -> i (Mandarin-style scripts; MOE lists 他 as
#    non-word thann, pronoun use is 伊 i).
MANUAL_WORDS = {
    '阿嬤': [('a', 1, False), ('ma', 2, False)],
    '生理': [('seng', 1, False), ('li', 2, False)],
    '生理人': [('seng', 1, False), ('li', 2, False), ('lang', 5, False)],
    '生理場': [('seng', 1, False), ('li', 2, False), ('tiunn', 5, False)],
    '做生理': [('tso', 3, False), ('seng', 1, False), ('li', 2, False)],
    '拚生理': [('piann', 3, False), ('seng', 1, False), ('li', 2, False)],
    '生理虎': [('seng', 1, False), ('li', 2, False), ('hoo', 2, False)],
    '萬一': [('ban', 7, False), ('it', 4, False)],
    '星期': [('sing', 1, False), ('ki', 5, False)],  # MOE headword is 禮拜; 星期 sing-kî in news scripts
    '千萬': [('tshian', 1, False), ('ban', 7, False)],  # idiom tshian-bān 'by all means', not 10^7
    '百二': [('pah', 4, False), ('ji', 7, False)],  # abbreviated 120 pah-jī
    '千二': [('tshing', 1, False), ('ji', 7, False)],  # abbreviated 1200 tshing-jī
    # 會-compounds missing from MOE headwords (news vocabulary; 會=huē in compounds,
    # modal ē only standalone). Readings composed from standard TL char readings.
    '峰會': [('hong', 1, False), ('hue', 7, False)],
    '記者會': [('ki', 3, False), ('tsia', 2, False), ('hue', 7, False)],
    '說明會': [('sueh', 4, False), ('bing', 5, False), ('hue', 7, False)],
    '座談會': [('tso', 7, False), ('tam', 5, False), ('hue', 7, False)],
    '研討會': [('gian', 2, False), ('tho', 2, False), ('hue', 7, False)],
    '展覽會': [('tian', 2, False), ('lam', 2, False), ('hue', 7, False)],
    '晚會': [('buan', 2, False), ('hue', 7, False)],
    '音樂會': [('im', 1, False), ('gak', 8, False), ('hue', 7, False)],
    '演唱會': [('ian', 2, False), ('tshiunn', 3, False), ('hue', 7, False)],
    '理事會': [('li', 2, False), ('su', 7, False), ('hue', 7, False)],
    '董事會': [('tong', 2, False), ('su', 7, False), ('hue', 7, False)],
    '校友會': [('hau', 7, False), ('iu', 2, False), ('hue', 7, False)],
    '家長會': [('ka', 1, False), ('tiunn', 2, False), ('hue', 7, False)],
    '讀書會': [('thak', 8, False), ('su', 1, False), ('hue', 7, False)],
    '全會': [('tsuan', 5, False), ('hue', 7, False)],
    '領會': [('nia', 2, False), ('hue', 7, False)],
}
MANUAL_CHARS = {'他': ('i', 1), '嬤': ('ma', 2)}

_NUM_DIGITS = {'零': 0, '一': 1, '二': 2, '三': 3, '四': 4, '五': 5, '六': 6, '七': 7, '八': 8, '九': 9}
_NUM_UNITS = {'十': 10, '百': 100, '千': 1000, '萬': 10000}
_NUM_CHARS = set(_NUM_DIGITS) | set(_NUM_UNITS)
# colloquial cardinal digit readings; 二 -> lī inside 十-compounds, nn̄g elsewhere
_CARD_DIGIT = {0: ('ling', 5), 1: ('tsit', 8), 2: ('nng', 7), 3: ('sann', 1), 4: ('si', 3),
               5: ('goo', 7), 6: ('lak', 8), 7: ('tshit', 4), 8: ('peh', 4), 9: ('kau', 2)}
_CARD_UNIT = {10: ('tsap', 8), 100: ('pah', 4), 1000: ('tshing', 1), 10000: ('ban', 7)}
# year digit-by-digit (literary): 二零二六 jī-lîng-jī-lio̍k
_YEAR_DIGIT = {0: ('ling', 5), 1: ('it', 4), 2: ('ji', 7), 3: ('sam', 1), 4: ('si', 3),
               5: ('ngoo', 2), 6: ('liok', 8), 7: ('tshit', 4), 8: ('peh', 4), 9: ('kau', 2)}

def _cardinal_sylls(value):
    """Colloquial cardinal reading -> [(base,tone,False)].
    Skipped intermediate units insert 零 lîng (一百零五 tsi̍t-pah-lîng-gōo)."""
    if value == 0:
        return [(*_CARD_DIGIT[0], False)]
    if value >= 10000:
        hi, lo = divmod(value, 10000)
        out = _cardinal_sylls(hi) + [(*_CARD_UNIT[10000], False)]
        if lo:
            if lo < 1000:
                out.append((*_CARD_DIGIT[0], False))
            out += _cardinal_sylls(lo)
        return out
    out = []
    skipped = False
    last_unit = None
    for unit in (1000, 100, 10):
        q, value = divmod(value, unit)
        if q == 0:
            if out and value:
                skipped = True
            continue
        if skipped:
            out.append((*_CARD_DIGIT[0], False)); skipped = False
        last_unit = unit
        if unit == 10:
            if q == 1:
                out.append((*_CARD_UNIT[10], False))
            elif q == 2:
                out.append(('li', 7, False)); out.append((*_CARD_UNIT[10], False))
            else:
                out.append((*_CARD_DIGIT[q], False)); out.append((*_CARD_UNIT[10], False))
        else:
            out.append((*_CARD_DIGIT[q], False)); out.append((*_CARD_UNIT[unit], False))
    if value:
        if skipped:
            out.append((*_CARD_DIGIT[0], False))
        # trailing digit: 二 after 十/百/千/萬 reads lī (十二 tsa̍p-lī);
        # 一 after 零 reads it (一萬零一 tsi̍t-bān-lîng-it)
        if value == 1 and out and (out[-1][0] == 'ling' or last_unit == 10):
            out.append(('it', 4, False))  # 十一 tsa̍p-it
        elif value == 2 and out:
            out.append(('li', 7, False))
        else:
            out.append((*_CARD_DIGIT[value], False))
    return out

def _ellipsis_head_value(head):
    """Colloquial ellipsis: 一二十=120, 一二十三=123, 一二三=123 (before 萬).
    Returns int or None when head is not an ellipsis form."""
    digs = []
    for c in head:
        if c in _NUM_DIGITS or c == '兩':
            digs.append(2 if c == '兩' else _NUM_DIGITS[c])
        elif c == '空':
            digs.append(0)
        elif c == '十':
            continue
        else:
            return None
    if len(digs) < 2 or digs[0] != 1:
        return None  # ellipsis attested for 一-initial heads; 五六十 is a range
    if head.endswith('十') and len(digs) == 2:
        return digs[0] * 100 + digs[1] * 10
    v = 0
    for d in digs:
        v = v * 10 + d
    return v

def _parse_chinese_numeral(run):
    """Chinese numeral run -> int value or None."""
    if not run or run[0] == '空' or any(c not in _NUM_CHARS and c not in ('空', '兩') for c in run):
        return None
    # ellipsis before 萬: 一二十萬=120萬, 一二三萬=123萬
    if '萬' in run:
        head, rest = run.split('萬', 1)
        hv = _ellipsis_head_value(head)
        if hv is not None:
            rv = _parse_chinese_numeral(rest) if rest else 0
            return None if rv is None else hv * 10000 + rv
    elif len(run) >= 3 and run[0] in _NUM_DIGITS and run[1] in _NUM_DIGITS:
        hv = _ellipsis_head_value(run)
        if hv is not None:
            return hv
    total, section, number = 0, 0, 0
    for c in run:
        if c == '兩':
            number = 2
        elif c == '空':
            number = 0
        elif c in _NUM_DIGITS:
            number = _NUM_DIGITS[c]
        elif c in _NUM_UNITS:
            u = _NUM_UNITS[c]
            if u == 10000:
                total += (section + number or 1) * u; section = 0; number = 0
            else:
                section += (number or 1) * u; number = 0
        else:
            return None
    return total + section + number

def _match_numeral(text, i):
    """At text[i], match a numeral run to normalize.
    Returns (word_text, [(base,tone,light)]) or None.
    Converts: 4-digit year before 年 (digit-by-digit), Chinese runs with
    十/百/千/萬 (cardinal), ASCII digit runs (year or cardinal <100000).
    Single numeral chars are left to the dictionary (一本, 十分鐘...)."""
    ch = text[i]
    if ch.isascii() and ch.isdigit():
        j = i
        while j < len(text) and text[j].isascii() and text[j].isdigit():
            j += 1
        run = text[i:j]
        if len(run) == 4 and j < len(text) and text[j] == '年':
            return run, [(*_YEAR_DIGIT[int(c)], False) for c in run]
        if len(run) == 1:
            return None  # single ASCII digit: existing DIGITS path
        value = int(run)
        if value >= 100000000:
            return run, [(*DIGITS[c], False) for c in run]
        return run, _cardinal_sylls(value)
    if ch in _NUM_CHARS or ch == '兩':
        j = i
        while j < len(text) and (text[j] in _NUM_CHARS or text[j] in ('兩', '空')):
            j += 1
        run = text[i:j]
        if len(run) == 4 and all(c in _NUM_DIGITS for c in run) and j < len(text) and text[j] == '年':
            return run, [(*_YEAR_DIGIT[_NUM_DIGITS[c]], False) for c in run]
        if len(run) >= 2 and any(c in _NUM_UNITS for c in run):
            if all(c in _NUM_UNITS for c in run):
                # 千百/百萬: unit-only runs read per-char (tshing-pah)
                return run, [(*_CARD_UNIT[_NUM_UNITS[c]], False) for c in run]
            if len(run) == 3 and run[2] == '十' and run[0] in _NUM_DIGITS and run[1] in _NUM_DIGITS and run[0] != '一':
                # range 五六十 gōo-la̍k-tsa̍p (fifty-sixty)
                return run, [(*_CARD_DIGIT[_NUM_DIGITS[run[0]]], False),
                             (*_CARD_DIGIT[_NUM_DIGITS[run[1]]], False),
                             (*_CARD_UNIT[10], False)]
            value = _parse_chinese_numeral(run)
            if value is not None and value < 100000000:
                # ellipsis forms read per-char with literary digits
                # (一二十萬 it-jī-tsa̍p-bān), matching gold transcripts
                head = run.split('萬', 1)[0] if '萬' in run else run
                if _ellipsis_head_value(head) is not None:
                    def pc(c):
                        if c == '三': return ('sann', 1, False)  # gold ellipsis 三=sann, not sam
                        if c == '兩': return ('nng', 7, False)
                        if c == '空': return ('khong', 3, False)
                        if c in _NUM_DIGITS: return (*_YEAR_DIGIT[_NUM_DIGITS[c]], False)
                        return (*_CARD_UNIT[_NUM_UNITS[c]], False)
                    return run, [pc(c) for c in run]
                sylls = _cardinal_sylls(value)
                if '空' in run:  # 空 reads khòng, not lîng (八千空五十七)
                    sylls = [('khong', 3, False) if b == 'ling' else (b, t, l) for b, t, l in sylls]
                return run, sylls
        return None
    return None

def _match_manual(text, i):
    for L in range(min(4, len(text) - i), 1, -1):
        w = text[i:i+L]
        if w in MANUAL_WORDS:
            return w, list(MANUAL_WORDS[w])
    return None

_DICT_SYLS = None
def _dict_syllables(d):
    global _DICT_SYLS
    if _DICT_SYLS is None:
        s = set()
        for sylls in d['words'].values():
            for base, tone, light in sylls: s.add(base)
        for base, tone in d['char_primary'].values(): s.add(base)
        _DICT_SYLS = s
    return _DICT_SYLS

def _s4(sylls):
    return [(b, t, l, 'manual') for b, t, l in sylls]

def _apply_manual_chars(seg):
    out = []
    for w, sylls, is_unk in seg:
        if sylls and len(w) == 1 and w in MANUAL_CHARS:
            b, t = MANUAL_CHARS[w]
            out.append((w, [(b, t, False, 'manual')], False))
        else:
            out.append((w, sylls, is_unk))
    return out

def load_dict(path=None):
    global _DICT
    if _DICT is None:
        if path is None:
            path = os.path.join(os.path.dirname(__file__), '..', 'data', 'dict.json')
        if os.path.exists(path):
            _DICT = json.load(open(path))
        else:
            # v1: dictionary data (CC BY-ND) is not redistributed; build it
            # locally with scripts/build_dictionary.py. TL entry still works
            # (valid finals fall back to nan_symbols.json); hanzi entry needs it.
            _DICT = {'words': {}, 'word_alts': {}, 'contractions': {},
                     'char_primary': {}, 'char_alts': {}, 'light_chars': {}}
    return _DICT

_FINALS = None
def _valid_finals(d):
    global _FINALS
    if _FINALS is None:
        from .tl import split_initial_final
        _FINALS = set()
        for sylls in d['words'].values():
            for base, tone, light in sylls: _FINALS.add(split_initial_final(base)[1])
        for base, tone in d['char_primary'].values(): _FINALS.add(split_initial_final(base)[1])
        _FINALS |= EXTRA_FINALS
        if len(_FINALS) <= len(EXTRA_FINALS):
            # no dictionary built yet: derive finals from shipped symbols
            import re as _re
            sp = os.path.join(os.path.dirname(__file__), '..', 'nan_symbols.json')
            if os.path.exists(sp):
                _syms = json.load(open(sp))
                _flist = _syms.get('finals', _syms) if isinstance(_syms, dict) else _syms
                for sym in _flist:
                    m = _re.match(r'^N?(.+?)[0-9]$', sym)
                    if m: _FINALS.add(m.group(1))
    return _FINALS

BOUNDARY_W = float(os.environ.get('FE_BOUNDARY_W', '2.5'))
_BOUND = None
def load_boundary():
    global _BOUND
    if _BOUND is None:
        path = os.path.join(os.path.dirname(__file__), '..', 'boundary.npz')
        if os.path.exists(path) and BOUNDARY_W != 0.0:
            import numpy as _np, zlib as _zlib
            _BOUND = (_np.load(path)['w'], _zlib.crc32)
        else:
            _BOUND = (None, None)
    return _BOUND

def _boundary_scores(run):
    w, crc = load_boundary()
    if w is None:
        return [0.0] * max(len(run) - 1, 0)
    mask = (1 << 18) - 1
    n = len(run)
    def ch(k): return run[k] if 0 <= k < n else ('^' if k < 0 else '$')
    out = []
    for i in range(n - 1):
        a, b = ch(i), ch(i+1)
        feats = [f'a={a}', f'b={b}', f'ab={a}{b}', f'pa={ch(i-1)}{a}', f'bn={b}{ch(i+2)}',
                 f'pab={ch(i-1)}{a}{b}', f'abn={a}{b}{ch(i+2)}', f'p2={ch(i-2)}', f'n2={ch(i+2)}',
                 f'p2pa={ch(i-2)}{ch(i-1)}{a}', f'bnn={b}{ch(i+2)}{ch(i+3)}',
                 f'pos={min(i,4)}', f'distend={min(n-2-i,4)}', 'bias']
        out.append(float(w[[crc(f.encode('utf-8')) & mask for f in feats]].sum()))
    return out

def _dp_segment(run, d, model):
    """Viterbi segmentation of a hanzi run with word-bigram scores.
    Returns list of (word, [(base,tone,light,src)], is_unk)."""
    words, char_primary = d['words'], d['char_primary']
    lexicon = model.get('lexicon', {})
    bigram = model.get('bigram', {})
    wtotal = model.get('_word_total', {})
    N, V = model.get('_N', 1), max(model.get('_V', 1), 1)
    BETA = 0.1
    def puni(w):
        if w in wtotal: c = wtotal[w]
        elif w in words:
            c = CONTRACTION_PSEUDO if len(words[w]) < len(w) else DICT_PSEUDO
        else: c = 0.05
        return (c + BETA) / (N + BETA * V)
    def trans(prev_w, w):
        bg = bigram.get(prev_w, {})
        prev_tot = wtotal.get(prev_w, sum(bg.values())) if prev_w != '^' else sum(bg.values())
        return math.log((bg.get(w, 0) + BIGRAM_ALPHA * puni(w)) / (prev_tot + BIGRAM_ALPHA))
    n = len(run)
    bscores = _boundary_scores(run) if BOUNDARY_W != 0.0 else [0.0] * max(n - 1, 0)
    # dp[pos]: dict last_word -> (score, prev_pos, prev_word, word)
    dp = [dict() for _ in range(n + 1)]
    dp[0]['^'] = (0.0, -1, None, None)
    for pos in range(n):
        if not dp[pos]: continue
        cands = []
        for L in range(1, min(MAX_WORD, n - pos) + 1):
            w = run[pos:pos+L]
            if w in lexicon or w in words:
                cands.append(w)
        if run[pos] not in cands:
            cands.append(run[pos])  # single-char fallback always available
        for prev_w, (score, _, _, _) in dp[pos].items():
            for w in cands:
                end = pos + len(w)
                bterm = BOUNDARY_W * (bscores[end-1] if end < n else 0.0)
                ns = score + trans(prev_w, w) + bterm
                slot = dp[pos+len(w)]
                if w not in slot or ns > slot[w][0]:
                    slot[w] = (ns, pos, prev_w, w)
    # best final state
    best_w = max(dp[n], key=lambda w: dp[n][w][0])
    path = []
    pos, w = n, best_w
    while pos > 0:
        _, ppos, prev_w, word = dp[pos][w]
        path.append(word); pos, w = ppos, prev_w
    path.reverse()
    out = []
    ci = 0
    for w in path:
        prev_c = run[ci-1] if ci > 0 else '^'
        next_c = run[ci+len(w)] if ci + len(w) < n else '$'
        if w in lexicon:
            sylls = [(b, t, l, 'lex') for b, t, l in _word_variant(model, w, prev_c, next_c)]
            out.append((w, sylls, False))
        elif w in words:
            sylls = [(s[0], s[1], s[2], 'dict') for s in words[w]]
            out.append((w, sylls, False))
        elif len(w) == 1:
            ch = w
            if ch in model.get('uni', {}):
                b, t, l = _ctx_best_reading(model, prev_c, ch, next_c, None)
                out.append((w, [(b, t, l, 'ctx')], False))
            elif ch in char_primary:
                b, t = char_primary[ch]
                out.append((w, [(b, t, False, 'dict')], False))
            else:
                out.append((w, None, True))
        ci += len(w)
    if os.environ.get('FE_ENSEMBLE', '0') == '1':
        _ensemble_override(model, run, out)
    else:
        _ctx_override(model, run, out)
        _perc_override(run, out)
    if os.environ.get('FE_LIGHT_MODEL', '0') == '1':
        _light_toggle(model, run, out)
    return out

_LIGHT = None
def load_light():
    global _LIGHT
    if _LIGHT is None:
        path = os.path.join(os.path.dirname(__file__), '..', 'light.npz')
        if os.path.exists(path):
            import numpy as _np, zlib as _zlib
            _LIGHT = (_np.load(path)['w'], _zlib.crc32)
        else:
            _LIGHT = (None, None)
    return _LIGHT

def _light_toggle(model, run, seg):
    """Binary light classifier stage: toggle light flag when log-odds pass
    thresholds (FE_LIGHT_ON for adding light, FE_LIGHT_OFF for removing)."""
    w, crc = load_light()
    if w is None:
        return
    mask = (1 << 18) - 1
    ON = float(os.environ.get('FE_LIGHT_ON', '1.0'))
    OFF = float(os.environ.get('FE_LIGHT_OFF', '-1.0'))
    words = [x[0] for x in seg]
    info = []
    for wi, (word, sylls, is_unk) in enumerate(seg):
        pw = words[wi-1] if wi > 0 else '^'
        nw = words[wi+1] if wi+1 < len(words) else '$'
        for j in range(len(word)):
            info.append((len(word), j, pw, nw))
    n = len(run)
    def ch(k): return run[k] if 0 <= k < n else ('^' if k < 0 else '$')
    flat = []
    ci = 0
    for si, (word, sylls, is_unk) in enumerate(seg):
        if sylls and len(sylls) == len(word):
            for j in range(len(word)):
                flat.append((si, j, ci + j))
        ci += len(word)
    uni = model.get('uni', {})
    for si, j, i in flat:
        c = run[i]
        wlen, pos, pw, nw = info[i]
        pos_tag = 'S' if wlen == 1 else ('B' if pos == 0 else ('E' if pos == wlen-1 else 'M'))
        f = [f'c={c}', f'p1={ch(i-1)}', f'n1={ch(i+1)}', f'p2={ch(i-2)}', f'n2={ch(i+2)}',
             f'p1c={ch(i-1)}{c}', f'cn1={c}{ch(i+1)}', f'p1cn1={ch(i-1)}{c}{ch(i+1)}',
             f'p2p1c={ch(i-2)}{ch(i-1)}{c}', f'cn1n2={c}{ch(i+1)}{ch(i+2)}',
             f'cp1={c}:{ch(i-1)}', f'cn1x={c}:{ch(i+1)}',
             f'last={i==n-1}', f'clast={c}:{i==n-1}', f'distend={min(n-1-i,3)}', f'cdistend={c}:{min(n-1-i,3)}',
             f'cpos={c}:{pos_tag}', f'wlen={wlen}', f'cwlen={c}:{wlen}',
             f'pwlen={len(pw)}', f'cpwlen={c}:{len(pw)}', 'bias']
        if len(pw) <= 2: f.append(f'cpw={c}:{pw}')
        if len(nw) <= 2: f.append(f'cnw={c}:{nw}')
        if len(pw) <= 3: f.append(f'pw={pw}')
        if len(nw) <= 3: f.append(f'nw={nw}')
        s = float(w[[crc(x.encode('utf-8')) & mask for x in f]].sum())
        b, t, l, src = seg[si][1][j]
        if not l and s > ON:
            seg[si][1][j] = (b, 0, True, 'ctx')
        elif l and s < OFF:
            # restore citation tone: most frequent non-light reading with same base
            best_tone, best_cnt = None, -1
            for rk, cnt in uni.get(c, {}).items():
                if rk.endswith('L'): continue
                rb, rt, _ = _parse_reading_key(rk)
                if rb == b and cnt > best_cnt:
                    best_tone, best_cnt = rt, cnt
            if best_tone is not None:
                seg[si][1][j] = (b, best_tone, False, 'ctx')

def _ensemble_override(model, run, seg):
    """Single-stage ensemble reading choice:
    score = perceptron + A*ctx_tables + B*lexicon_variant_logprob + src_bonus.
    Override current reading when best beats it by FE_ENS_MARGIN."""
    perc = load_perceptron()
    if not perc:
        _ctx_override(model, run, seg); return
    import sys as _sys
    _root = os.path.join(os.path.dirname(__file__), '..')
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    from features import run_features
    feats, dp_reading = run_features(run, seg)
    weights = perc['weights']; cands_map = perc['candidates']
    mask = perc['_mask']; crc = perc['_crc']
    A = float(os.environ.get('FE_ENS_A', '2.0'))
    B = float(os.environ.get('FE_ENS_B', '3.0'))
    BONUS_LEX = float(os.environ.get('FE_ENS_BONUS_LEX', '2.0'))
    BONUS_DICT = float(os.environ.get('FE_ENS_BONUS_DICT', '2.0'))
    MARGIN = float(os.environ.get('FE_ENS_MARGIN', '0.0'))
    lexicon = model.get('lexicon', {})
    flat = []
    ci = 0
    for si, (w, sylls, is_unk) in enumerate(seg):
        if sylls and len(sylls) == len(w):
            for j in range(len(w)):
                flat.append((si, j, ci + j))
        ci += len(w)
    n = len(run)
    for si, j, cidx in flat:
        c = run[cidx]
        p = run[cidx-1] if cidx > 0 else '^'
        nx = run[cidx+1] if cidx + 1 < n else '$'
        cur_syl = seg[si][1][j]
        cur_key = _reading_key(cur_syl[0], cur_syl[1], cur_syl[2])
        ctx_scores = _ctx_scores(model, p, c, nx)
        cand = set(cands_map.get(c, [])) | set(ctx_scores) | {cur_key}
        fh = [crc(f.encode('utf-8')) & mask for f in feats[cidx]]
        # lexicon variant position log-probs
        lex_scores = {}
        w = seg[si][0]
        if w in lexicon:
            tot = sum(lexicon[w].values())
            pos_counts = {}
            for sk, cnt in lexicon[w].items():
                parts = sk.split('|')
                if j < len(parts):
                    pos_counts[parts[j]] = pos_counts.get(parts[j], 0) + cnt
            for rk, cnt in pos_counts.items():
                lex_scores[rk] = math.log((cnt + 0.1) / (tot + 0.1 * max(len(pos_counts), 1)))
        def score(rk):
            wts = weights.get(rk, {})
            s = sum(wts.get(f, 0.0) for f in fh)
            s += A * ctx_scores.get(rk, -12.0)
            s += B * lex_scores.get(rk, -6.0 if w in lexicon else 0.0)
            if rk == cur_key:
                if len(cur_syl) > 3 and cur_syl[3] == 'lex': s += BONUS_LEX
                elif len(cur_syl) > 3 and cur_syl[3] == 'dict' and len(w) > 1: s += BONUS_DICT
            return s
        scored = {rk: score(rk) for rk in cand}
        best = max(scored, key=scored.get)
        if best != cur_key and scored[best] - scored[cur_key] > MARGIN:
            b, t, l = _parse_reading_key(best)
            seg[si][1][j] = (b, t, l, 'ctx')

def segment_hanzi(text, d):
    """Corpus-model segmentation (repair). Falls back to dictionary
    longest-match when no model is present.
    Returns list of (hanzi_word, [(base,tone,light,src)], is_unk)."""
    model = load_model()
    if not model:
        return _segment_hanzi_dict(text, d)
    out = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in PUNCT:
            out.append((ch, None, False)); i += 1; continue
        if ch in DIGITS:
            out.append((ch, [(*DIGITS[ch], False, 'dict')], False)); i += 1; continue
        if (ch.isascii() and ch.isalpha()) or (0x00C0 <= ord(ch) <= 0x024F) or (0x1E00 <= ord(ch) <= 0x1EFF):
            j = i
            while j < len(text) and ((text[j].isascii() and text[j].isalnum()) or text[j] in '-' or 0x0300 <= ord(text[j]) <= 0x036F or 0x00C0 <= ord(text[j]) <= 0x024F or 0x1E00 <= ord(text[j]) <= 0x1EFF):
                j += 1
            from .tl import parse_tl_text as _ptt, split_initial_final as _sif
            sylls = [s for kind, val in _ptt(text[i:j]) if kind == 'word' for s in val]
            finals = _valid_finals(d)
            if sylls and all(_sif(b)[1] in finals for b, t, l in sylls):
                out.append((text[i:j], [(b, t, l, 'dict') for b, t, l in sylls], False))
            else:
                out.append((text[i:j], None, True))
            i = j; continue
        j = i
        while j < len(text) and text[j] not in PUNCT and text[j] not in DIGITS and not (text[j].isascii() and text[j].isalpha()) and not (0x00C0 <= ord(text[j]) <= 0x024F) and not (0x1E00 <= ord(text[j]) <= 0x1EFF):
            j += 1
        out.extend(_apply_manual_chars(_dp_segment(text[i:j], d, model)))
        i = j
    return _apply_manual_numeral_spans(out, text)

def _apply_manual_numeral_spans(seg, text):
    """Post-DP span replacement for manual words + numeral runs.
    Preserves DP context for neighbouring chars (no run splitting).
    Spans whose boundary cuts a contraction entry are left untouched."""
    spans = []  # (start, end, sylls4)
    i = 0
    while i < len(text):
        man = _match_manual(text, i)
        if man:
            spans.append((i, i + len(man[0]), _s4(man[1]))); i += len(man[0]); continue
        num = _match_numeral(text, i)
        if num:
            spans.append((i, i + len(num[0]), _s4(num[1]))); i += len(num[0]); continue
        i += 1
    if not spans:
        return seg
    # entry char offsets
    offs = []
    pos = 0
    for w, sylls, is_unk in seg:
        offs.append((pos, pos + len(w))); pos += len(w)
    out = []
    si = 0
    for (st, en, sylls4) in spans:
        # emit entries before span
        while si < len(seg) and offs[si][1] <= st:
            out.append(seg[si]); si += 1
        # collect entries overlapping [st,en)
        j = si
        while j < len(seg) and offs[j][0] < en:
            j += 1
        overlap = seg[si:j]
        # boundary-cut check: entry crossing st or en must split 1-1 per char
        ok = True
        for k, (w, sylls, is_unk) in enumerate(overlap):
            o0, o1 = offs[si + k]
            if (o0 < st < o1) or (o0 < en < o1):
                if not sylls or len(sylls) != len(w):
                    ok = False
        if not ok:
            continue  # leave DP output untouched for this span
        # emit prefix part of first crossing entry
        if overlap:
            w0, s0, u0 = overlap[0]
            o0, o1 = offs[si]
            if o0 < st:
                out.append((w0[:st - o0], s0[:st - o0], u0))
        out.append((text[st:en], sylls4, False))
        # emit suffix part of last crossing entry
        if overlap:
            w1, s1, u1 = overlap[-1]
            o0, o1 = offs[si + len(overlap) - 1]
            if en < o1:
                out.append((w1[en - o0:], s1[en - o0:], u1))
        si = j
    while si < len(seg):
        out.append(seg[si]); si += 1
    return out

def _segment_hanzi_dict(text, d):
    """Original longest-match segmentation (fallback)."""
    words, char_primary = d['words'], d['char_primary']
    out = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in PUNCT:
            out.append((ch, None, False)); i += 1; continue
        if ch in DIGITS:
            num = _match_numeral(text, i)
            if num:
                out.append((num[0], _s4(num[1]), False)); i += len(num[0]); continue
            out.append((ch, [(*DIGITS[ch], False, 'dict')], False)); i += 1; continue
        if (ch.isascii() and ch.isalpha()) or (0x00C0 <= ord(ch) <= 0x024F) or (0x1E00 <= ord(ch) <= 0x1EFF):
            j = i
            while j < len(text) and ((text[j].isascii() and text[j].isalnum()) or text[j] in '-' or 0x0300 <= ord(text[j]) <= 0x036F or 0x00C0 <= ord(text[j]) <= 0x024F or 0x1E00 <= ord(text[j]) <= 0x1EFF):
                j += 1
            from .tl import parse_tl_text as _ptt, split_initial_final as _sif
            sylls = [s for kind, val in _ptt(text[i:j]) if kind == 'word' for s in val]
            finals = _valid_finals(d)
            if sylls and all(_sif(b)[1] in finals for b, t, l in sylls):
                out.append((text[i:j], [(b, t, l, 'dict') for b, t, l in sylls], False))
            else:
                out.append((text[i:j], None, True))
            i = j; continue
        man = _match_manual(text, i)
        if man:
            out.append((man[0], _s4(man[1]), False)); i += len(man[0]); continue
        num = _match_numeral(text, i)
        if num:
            out.append((num[0], _s4(num[1]), False)); i += len(num[0]); continue
        matched = None
        for L in range(min(MAX_WORD, len(text)-i), 1, -1):
            w = text[i:i+L]
            if w in words:
                matched = (w, [(s[0], s[1], s[2], 'dict') for s in words[w]]); break
        if matched:
            out.append((matched[0], matched[1], False)); i += len(matched[0]); continue
        if ch in MANUAL_CHARS:
            b, t = MANUAL_CHARS[ch]
            out.append((ch, [(b, t, False, 'manual')], False))
        elif ch in char_primary:
            b, t = char_primary[ch]
            out.append((ch, [(b, t, False, 'dict')], False))
        else:
            out.append((ch, None, True))
        i += 1
    return out

ALWAYS_LIGHT = {'啦','喔','欸','嘿'}
FINAL_LIGHT = {'啊','乎','矣'}  # light only phrase-finally; medial keeps citation (ah4->a2 etc.)
PRONOUN_BASES = {('gua',2),('li',2),('i',1),('lan',2),('guan',2),('lin',2),('in',1)}

def _apply_light_rules(sylls):
    n = len(sylls)
    for i, s in enumerate(sylls):
        if getattr(s, 'src', 'dict') in ('lex', 'ctx'):
            continue  # corpus-learned light flags stand (repair)
        ch = s.hanzi
        if ch in ALWAYS_LIGHT:
            s.light, s.tone = True, 0
        elif ch in FINAL_LIGHT:
            nxt = sylls[i+1] if i+1 < n else None
            if nxt is None or nxt.hanzi in ALWAYS_LIGHT or nxt.light:
                s.light, s.tone = True, 0
        elif ch == '咧':
            if i == n-1:
                s.base, s.tone, s.light = 'leh', 0, True
            else:
                s.base, s.tone, s.light = 'teh', 4, False
        elif ch in ('來','去'):
            prev = sylls[i-1] if i > 0 else None
            nxt = sylls[i+1] if i+1 < n else None
            if prev and (prev.base, prev.tone) not in PRONOUN_BASES and \
               (nxt is None or nxt.hanzi in ('的','矣','啦','啊','喔','咧','乎') or nxt.light):
                s.light, s.tone = True, 0
        elif s.light and ch not in ALWAYS_LIGHT and ch not in FINAL_LIGHT:
            s.light = False  # dictionary light flag honoured only for particles

def _phones_from_phrases(phrases, accent):
    """phrases: list of phrases; each phrase = list of (word_syllables, word_hanzi_list).
    Returns phones, per-syllable records."""
    all_records = []
    for phrase in phrases:
        sylls = []
        wid = 0
        for wsylls, whanzi in phrase:
            for j, st in enumerate(wsylls):
                base, tone, light = st[0], st[1], st[2]
                s = Syl(base=base, tone=tone, light=light, word_id=wid,
                        hanzi=whanzi[j] if j < len(whanzi) else '')
                s.src = st[3] if len(st) > 3 else 'dict'
                sylls.append(s)
            wid += 1
        _apply_light_rules(sylls)
        apply_sandhi(sylls, accent)
        all_records.extend(sylls)
    return all_records

def text_to_phones(text, accent='north', dict_path=None):
    d = load_dict(dict_path)
    text = re.sub(r'\s+', '', text)
    seg = segment_hanzi(text, d)
    # build phrases split at phrase punctuation; track norm_text alignment
    norm_chars, word2ph, phones = [], [], []
    syllable_records = []
    unk = 0
    phrase = []   # list of (wsylls, whanzi_chars, norm_positions)
    def flush(phrase):
        nonlocal phones, word2ph
        if not phrase: return
        recs = _phones_from_phrases([[ (w[0], w[1]) for w in phrase]], accent)
        syllable_records.extend(recs)
        ri = 0
        for wsylls, whanzi, positions in phrase:
            # assign phones to hanzi chars; contraction (fewer sylls than chars):
            # split first syllable's phones across chars when possible
            per_char = [0]*len(whanzi)
            char_phones = [[] for _ in whanzi]
            for si, s in enumerate(recs[ri:ri+len(wsylls)]):
                ph = syllable_phones(s.surface_base, s.surface_tone)
                ci = min(si, len(whanzi)-1)
                char_phones[ci].extend(ph)
            ri += len(wsylls)
            for ci, ph in enumerate(char_phones):
                if not ph: ph = []
                phones.extend(ph); word2ph[positions[ci]] = len(ph)
    for word, wsylls, is_unk in seg:
        if wsylls is None and not is_unk:  # punctuation
            flush(phrase); phrase = []
            norm_chars.append(word); word2ph.append(1); phones.append('SP')
            continue
        if is_unk:
            flush(phrase); phrase = []
            for ci, ch2 in enumerate(word):
                norm_chars.append(ch2); word2ph.append(1 if ci == 0 else 0)
            phones.append('UNK'); unk += 1
            continue
        positions = []
        for ch in word:
            positions.append(len(norm_chars)); norm_chars.append(ch); word2ph.append(0)
        phrase.append((wsylls, list(word), positions))
    flush(phrase)
    norm_text = ''.join(norm_chars)
    assert len(norm_text) == len(word2ph) and sum(word2ph) == len(phones), (norm_text, word2ph, phones)
    return {'phones': phones, 'word2ph': word2ph, 'norm_text': norm_text,
            'syllables': syllable_records, 'unk_count': unk, 'segmentation': seg}

def tl_to_phones(tl_text, hanzi=None, accent='north'):
    items = parse_tl_text(tl_text)
    phrases, cur = [], []
    puncts = []  # (phrase_index_after, char)
    for kind, val in items:
        if kind == 'punct':
            if val in PHRASE_PUNCT or val in ('.','?','!'):
                if cur: phrases.append(cur); cur = []
                puncts.append((len(phrases)-1, val))
            continue
        cur.append((val, []))
    if cur: phrases.append(cur)
    recs_all = []
    for phrase in phrases:
        recs_all.extend(_phones_from_phrases([phrase], accent))
    phones = []
    per_syl = []
    from .tl import split_initial_final as _sif
    finals = _valid_finals(load_dict())
    unk = 0
    dict_syls = _dict_syllables(load_dict())
    for s in recs_all:
        if _sif(s.surface_base)[1] not in finals:
            mb = poj_map_base(s.surface_base)
            if mb != s.surface_base and mb in dict_syls:
                ph = syllable_phones(mb, s.surface_tone)
            else:
                ph = ['UNK']; unk += 1
        else:
            ph = syllable_phones(s.surface_base, s.surface_tone)
        per_syl.append(len(ph)); phones.extend(ph)
    # norm_text
    hanzi_chars = []
    if hanzi:
        hanzi_chars = [c for c in hanzi if c not in PUNCT and not c.isspace()]
    if hanzi and len(hanzi_chars) == len(recs_all):
        norm_text = ''.join(hanzi_chars); word2ph = list(per_syl)
        # append final punctuation as SP if TL text ends with punct
        if puncts:
            norm_text += puncts[-1][1]; word2ph.append(1); phones.append('SP')
    else:
        norm_text = '音'*len(recs_all); word2ph = list(per_syl)
    assert len(norm_text) == len(word2ph) and sum(word2ph) == len(phones)
    return {'phones': phones, 'word2ph': word2ph, 'norm_text': norm_text,
            'syllables': recs_all, 'unk_count': unk, 'items': items}

def filelist_entry(wav_path, speaker, text):
    """GPT-SoVITS filelist line: wav|speaker|language|text"""
    return f"{wav_path}|{speaker}|nan|{text}"
