# -*- coding: utf-8 -*-
"""Tai-lo (TL) diacritic <-> number-tone conversion and syllable parsing.

Citation tones: 1,2,3,4,5,7,8 (6 merged into 7 in common accent).
Tone 0 = light/neutral tone (written with -- in TL orthography).
Tone 9 (double acute, rare, e.g. contracted syllables) is parsed as 9
and normalised to 8 at the phone layer.
"""
import re, unicodedata

MARK2TONE = {'́':2, '̀':3, '̂':5, '̄':7, '̍':8, '̋':9}
TONE2MARK = {2:'́', 3:'̀', 5:'̂', 7:'̄', 8:'̍', 9:'̋'}
CHECKED_CODAS = ('p','t','k','h')
INITIALS = ['tsh','ts','kh','ph','th','ng','p','t','k','b','g','l','m','n','s','j','h']
# vowel letters that can carry a tone mark, in TL placement priority order
_VOWEL_PRIORITY = ['a','o','e','i','u','m','ng']

def _poj_normalize(s):
    """Light POJ->TL normalisation (Suisiann/MOE are TL; this is a safety net)."""
    s = s.replace('ⁿ','nn').replace('o͘','oo').replace('O͘','Oo').replace('ı','i')
    s = re.sub(r'(?i)chh', lambda m: 'Tsh' if m.group(0)[0].isupper() else 'tsh', s)
    s = re.sub(r'(?i)ch', lambda m: 'Ts' if m.group(0)[0].isupper() else 'ts', s)
    return s

def poj_map_base(base):
    """POJ spelling -> TL base (final oa->ua, oe->ue, ek->ik)."""
    for a, b in (('oa', 'ua'), ('oe', 'ue'), ('ek', 'ik')):
        if base.endswith(a):
            return base[:-len(a)] + b
    return base

def parse_syllable_diacritic(syl):
    """One TL syllable with diacritics -> (base_without_tone, tone:int).

    Unmarked syllables: tone 4 if checked coda, else tone 1.
    """
    syl = _poj_normalize(syl.strip())
    if not syl:
        return '', 0
    nfd = unicodedata.normalize('NFD', syl)
    tone = None
    base_chars = []
    for ch in nfd:
        if ch in MARK2TONE:
            tone = MARK2TONE[ch]
        else:
            base_chars.append(ch)
    base = ''.join(base_chars).lower()
    if tone is None:
        tone = 4 if base.endswith(CHECKED_CODAS) else 1
    return base, tone

def split_initial_final(base):
    """base (no tone) -> (initial, final). Zero initial -> ('', final)."""
    for ini in INITIALS:
        if base.startswith(ini) and len(base) > len(ini):
            rest = base[len(ini):]
            # 'ng' initial vs syllabic 'ng' final: bare ng/m are finals
            return ini, rest
    return '', base

def is_checked(base):
    return base.endswith(CHECKED_CODAS)

def render_diacritic(base, tone):
    """(base, tone) -> TL diacritic syllable (for round-trip checks)."""
    if tone in (0,1,4):
        return base
    mark = TONE2MARK.get(tone,'')
    # tone mark placement: a > o/e (first of ou/oe diphthongs handled simply) > i/u > m/ng
    # TL rule: mark on a if present; else on o or e; else on the vowel of iu/ui (second); else m/ng.
    idx = None
    if 'a' in base: idx = base.index('a')
    elif 'oo' in base: idx = base.index('oo')
    elif 'o' in base: idx = base.index('o')
    elif 'e' in base: idx = base.index('e')
    elif 'iu' in base: idx = base.index('iu')+1
    elif 'ui' in base: idx = base.index('ui')+1
    elif 'i' in base: idx = base.index('i')
    elif 'u' in base: idx = base.index('u')
    elif 'm' in base: idx = base.index('m')
    elif 'ng' in base: idx = base.index('ng')
    if idx is None: return base
    return base[:idx+1] + mark + base[idx+1:]

def to_number_syllable(syl_diacritic):
    base, tone = parse_syllable_diacritic(syl_diacritic)
    return f"{base}{tone}"

def parse_tl_text(text):
    """Parse TL diacritic text into words of syllables.

    Returns list of items: ('word', [(base,tone,light),...]) or ('punct', ch).
    '--' marks following syllables in the word as light tone (tone 0).
    Hyphens split syllables; spaces split words.
    """
    text = _poj_normalize(text)
    items = []
    # tokenise keeping punctuation
    tokens = re.findall(r"[A-Za-zÀ-ɏḀ-ỿ̍̋̀-ͯⁿ]+(?:--?[A-Za-zÀ-ɏḀ-ỿ̍̋̀-ͯⁿ]+)*|[^\sA-Za-zÀ-ɏḀ-ỿ]", text)
    for tok in tokens:
        if re.fullmatch(r"[^\w\s]", tok, flags=re.UNICODE) and not re.search(r"[A-Za-zÀ-ɏḀ-ỿ]", tok):
            items.append(('punct', tok)); continue
        parts = tok.split('--')
        sylls = []
        for pi, part in enumerate(parts):
            light = pi > 0
            for s in part.split('-'):
                if not s: continue
                base, tone = parse_syllable_diacritic(s)
                if light: tone = 0
                sylls.append((base, tone, light))
        if sylls: items.append(('word', sylls))
    return items
