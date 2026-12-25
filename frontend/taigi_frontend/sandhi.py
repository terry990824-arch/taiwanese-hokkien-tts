# -*- coding: utf-8 -*-
"""Taiwanese Hokkien tone sandhi (northern/Taipei accent).

Rules follow MOE《臺羅標注說明》mainstream table (see docs/sandhi-rules.md):
  1->7, 2->1, 3->2, 5->7 (north; south 5->3 selectable),
  7->3, 4(-p/-t/-k)->8, 4(-h)->2 (h dropped), 8(-p/-t/-k)->4, 8(-h)->3 (h dropped).
Special:
  - A-sandhi before diminutive a2 (仔): 1->7, 2->1, 3->1, 5->7, 7->7,
    checked like general but -h: 4->1, 8->7 (h dropped).
  - Lexical: tsit8 (一) -> 3 when sandhi applies.
  - Demonstratives tsit4/hit4/tsia1/hia1 keep citation tone (no sandhi).
  - Light-tone syllables (tone 0): preceding syllable keeps citation;
    light syllable itself stays 0; a tone-group boundary follows it.
Tone-group (domain) model v1:
  - Punctuation closes a group (last syllable keeps citation).
  - Inside a phrase, syllables sandhi except the group-final one.
  - A group break is inserted BEFORE a standalone function word in
    BREAK_BEFORE when the preceding word is a multi-syllable content word
    (simplified prosodic rule; cf. docs). Pronoun-headed chains do not break.
  - A group break follows a multi-syllable dictionary word when the next
    word starts a new predicate chunk? No: v1 keeps one group per phrase
    except BREAK_BEFORE breaks and light-tone breaks. (Audit measures this.)
"""
from dataclasses import dataclass

GENERAL = {1:7, 2:1, 3:2, 7:3}
A_SANDHI = {1:7, 2:1, 3:1, 5:7, 7:7}
LEXICAL_T3 = {'tsit'}          # tsit8 -> 3
NO_SANDHI = {('tsit',4), ('hit',4), ('tsia',1), ('hia',1)}  # 這/彼/遮/遐
BREAK_BEFORE = {('e',5), ('si',7), ('kau',3), ('tui',3), ('kah',4), ('kap',4),
                ('long',2), ('ma',7), ('to',7), ('khi',3), ('lai',5),
                ('chin',1), ('tsin',1), ('e',7), ('beh',4), ('tioh',8),
                ('ti',7), ('teh',4), ('leh',4), ('kong',2), ('koh',4)}
PRONOUNS = {('gua',2), ('li',2), ('i',1), ('lan',2), ('guan',2), ('lin',2), ('in',1)}

@dataclass
class Syl:
    base: str
    tone: int            # citation tone (0 = light)
    light: bool = False
    word_id: int = 0
    hanzi: str = ''
    surface_base: str = ''
    surface_tone: int = -1
    group_final: bool = False

def _checked_kind(base):
    if base.endswith(('p','t','k')): return 'ptk'
    if base.endswith('h'): return 'h'
    return ''

def sandhi_one(base, tone, accent='north', before_a=False):
    """Return (surface_base, surface_tone) for a non-final syllable."""
    kind = _checked_kind(base)
    if before_a:
        if kind == 'ptk': return base, (8 if tone == 4 else 4)
        if kind == 'h': return base[:-1], (1 if tone == 4 else 7)
        return base, A_SANDHI.get(tone, tone)
    if kind == 'ptk':
        if base in LEXICAL_T3 and tone == 8: return base, 3
        return base, (8 if tone == 4 else 4)
    if kind == 'h':
        return base[:-1], (2 if tone == 4 else 3)
    if tone == 5:
        return base, (7 if accent == 'north' else 3)
    return base, GENERAL.get(tone, tone)

def apply_sandhi(sylls, accent='north'):
    """sylls: list[Syl] for ONE phrase (no punctuation inside).
    Fills surface_base/surface_tone/group_final in place. Returns sylls."""
    n = len(sylls)
    if n == 0: return sylls
    # word spans
    words = []
    for s in sylls:
        if words and words[-1][0] == s.word_id: words[-1][1].append(s)
        else: words.append((s.word_id, [s]))
    # decide group breaks: break_before_word[i] True -> word i starts new group
    break_before = [False]*len(words)
    for i in range(1, len(words)):
        prev_word = words[i-1][1]; cur_word = words[i][1]
        prev_light = prev_word[-1].light or prev_word[-1].tone == 0
        if prev_light:
            break_before[i] = True; continue
        cur_first = cur_word[0]
        if len(cur_word) == 1 and (cur_first.base, cur_first.tone) in BREAK_BEFORE:
            prev_is_pronoun = len(prev_word) == 1 and (prev_word[0].base, prev_word[0].tone) in PRONOUNS
            prev_multi = len(prev_word) >= 2
            if prev_multi and not prev_is_pronoun:
                break_before[i] = True
    # group-final flags
    for wi, (_, ws) in enumerate(words):
        is_last_word = wi == len(words)-1
        next_breaks = (not is_last_word) and break_before[wi+1]
        for si, s in enumerate(ws):
            s.group_final = (si == len(ws)-1) and (is_last_word or next_breaks)
    # light syllables: preceding keeps citation (mark group-final), light stays 0
    for i, s in enumerate(sylls):
        if s.light or s.tone == 0:
            s.surface_base, s.surface_tone = s.base, 0
            if i > 0: sylls[i-1].group_final = True
    for i, s in enumerate(sylls):
        if s.light or s.tone == 0: continue
        nxt = sylls[i+1] if i+1 < n else None
        before_a = bool(nxt and nxt.base == 'a' and nxt.tone == 2 and not nxt.light
                        and nxt.word_id == s.word_id)
        if s.group_final or (s.base, s.tone) in NO_SANDHI:
            s.surface_base, s.surface_tone = s.base, s.tone
        else:
            s.surface_base, s.surface_tone = sandhi_one(s.base, s.tone, accent, before_a)
    return sylls
