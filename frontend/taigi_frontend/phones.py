# -*- coding: utf-8 -*-
"""TL syllable -> GPT-SoVITS phones. Phone = [initial] + final-with-surface-tone.
Final keeps nasalisation (nn) and checked codas; surface -h checked forms have
already dropped h in sandhi (tone 2/3 open syllables). Tone 9 -> 8. Tone 0 = light.
Symbols: initials + finals(observed in dictionary x tones) + SP + UNK + pad '_'.
"""
import json, os
from .tl import split_initial_final

INITIAL_SYMBOLS = ['p','ph','b','m','t','th','n','l','k','kh','g','ng','ts','tsh','s','j','h']
SPECIALS = ['SP','UNK']
PAD = '_'
# Finals attested in TL usage but absent from the MOE-derived dictionary
# (kautian orthography never writes eng; CV transcripts + project-lead TL use
# seng/heng/teng...). Independent phonology supplement, repair 2026-12-17.
EXTRA_FINALS = {'eng'}

def syllable_phones(surface_base, surface_tone):
    tone = 8 if surface_tone == 9 else surface_tone
    ini, fin = split_initial_final(surface_base)
    phones = []
    if ini: phones.append(ini)
    phones.append(f"{fin}{tone}")
    return phones

def build_symbols(dict_path):
    d = json.load(open(dict_path))
    finals = set()
    def add(base):
        _, fin = split_initial_final(base); finals.add(fin)
    for sylls in d['words'].values():
        for base, tone, light in sylls: add(base)
    for base, tone in d['char_primary'].values(): add(base)
    # surface variants: -h dropped forms
    extra = {f[:-1] for f in finals if f.endswith('h')}
    finals |= extra
    finals |= EXTRA_FINALS
    symbols = [PAD] + INITIAL_SYMBOLS + sorted(f"{f}{t}" for f in finals for t in (0,1,2,3,4,5,7,8)
                                               if not (f.endswith(('p','t','k','h')) and t not in (0,4,8,3)))
    # checked finals with tone 3 only via lexical tsit; keep all generated above simple:
    symbols += SPECIALS
    return symbols

def symbols_markdown(symbols):
    finals = [s for s in symbols if s not in INITIAL_SYMBOLS+SPECIALS+[PAD]]
    return finals
