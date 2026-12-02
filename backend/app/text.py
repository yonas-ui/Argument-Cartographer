"""Tokenising and the small amount of language knowledge the offline engine uses."""
import re

import snowballstemmer

_stemmer = snowballstemmer.stemmer("english")

STOP = set("""
a an the and or but if then than that this these those there here of to in on at by for with from as into
about over under up down out off is are was were be been being am do does did done have has had having i you
he she it we they me him her us them my your his its our their what which who whom whose when where why how
will would can could should may might must shall just very really also still even only so too such own
think believe say says said get got like thing things way much many some any all one lot because since
while whether either both each every own yes yeah okay however actually honestly basically
""".split())

NEGATION_WORDS = {"not", "no", "never", "neither", "nor", "cannot", "nobody", "nothing", "none", "hardly", "barely"}
NEGATION = re.compile(r"\b(?:not|no|never|neither|nor|cannot|nobody|nothing|none|hardly|barely)\b|n't\b", re.I)
WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")

_ANTONYMS = [
    ("improve", "worsen"), ("improve", "harm"), ("improve", "hurt"), ("boost", "hurt"), ("boost", "harm"),
    ("increase", "decrease"), ("increase", "reduce"), ("raise", "lower"), ("help", "hurt"), ("help", "harm"),
    ("benefit", "harm"), ("better", "worse"), ("good", "bad"), ("safe", "dangerous"), ("safe", "unsafe"),
    ("cheap", "expensive"), ("cheap", "costly"), ("cheaper", "expensive"), ("cheaper", "costlier"), ("cheaper", "pricier"), ("more", "less"), ("higher", "lower"), ("faster", "slower"),
    ("easier", "harder"), ("effective", "ineffective"), ("productive", "unproductive"), ("rise", "fall"),
    ("gain", "lose"), ("grow", "shrink"), ("true", "false"), ("legal", "illegal"), ("fair", "unfair"),
    ("strong", "weak"), ("success", "failure"), ("win", "lose"), ("support", "oppose"), ("save", "waste"),
]


def stem(word: str) -> str:
    return word if word.isdigit() else _stemmer.stemWord(word)


ANTONYM = {}
for _a, _b in _ANTONYMS:
    ANTONYM.setdefault(stem(_a), set()).add(stem(_b))
    ANTONYM.setdefault(stem(_b), set()).add(stem(_a))


def tokens(text: str) -> list[str]:
    """Content words, lower-cased and stemmed. Negations are handled separately."""
    out = []
    for w in WORD.findall(text.lower()):
        if w.endswith("n't"):
            continue
        w = w.split("'")[0]
        if not w or w in STOP or w in NEGATION_WORDS:
            continue
        w = stem(w)
        if len(w) >= 2:
            out.append(w)
    return out


def negations(text: str) -> int:
    return len(NEGATION.findall(text))


def antonym_hits(a: list[str], b: list[str]) -> int:
    """Count word pairs that appear as opposites across the two claims."""
    sa, sb = set(a), set(b)
    return sum(1 for w in sa - sb for opp in ANTONYM.get(w, ()) if opp in sb and opp not in sa)
