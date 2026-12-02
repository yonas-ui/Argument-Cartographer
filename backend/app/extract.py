"""Claim extraction: a rule-based offline extractor and an LLM extractor."""
import re
from dataclasses import dataclass

from .parse import Turn, sentences, split_lines
from .text import negations, tokens

EVIDENCE = re.compile(
    r"\d+(?:\.\d+)?\s*(?:%|percent|per cent)|\b(?:19|20)\d{2}\b|\baccording to\b"
    r"|\b(?:study|survey|report|research|paper|analysis|poll|data|statistics|experiment)s?\s+"
    r"(?:found|show|shows|showed|says|said|reveal|reveals|revealed|reported|suggests|suggested|indicates|"
    r"indicated|covered|counted)\b|\bfor (?:example|instance)\b|\be\.g\.|https?://",
    re.I,
)
REASON = re.compile(r",?\s+(?:because|given that|since(?!\s+\d))\s+", re.I)
REBUT_START = re.compile(
    r"^(?:but|however|actually|no|nope|wrong|nonsense|not really|that's not|on the contrary|yet|except)\b"
    r"|^(?:yes|yeah|sure|okay|ok|true|fair enough)[,.]?\s+(?:but|however)\b", re.I)
AGREE_START = re.compile(
    r"^(?:yes|yeah|exactly|indeed|agreed|right|true|moreover|furthermore|likewise|plus|similarly)\b", re.I)
STANCE_REBUT = re.compile(
    r"\b(?:disagree|wrong|nonsense|false|incorrect|untrue|bogus|doubt|misleading|flawed|biased|exaggerated|"
    r"outdated|inaccurate|dubious|myth|overstated|absurd|ridiculous)\b|no way", re.I)
FILLER = re.compile(r"^(?:thanks|thank you|lol|haha|hello|hi|hey|ok|okay|good morning|good point)\b", re.I)
STANCE_AGREE = re.compile(r"\b(?:true|right|correct|accurate|agree|agreed|exactly|indeed|fair|good point|same)\b", re.I)


@dataclass
class RawClaim:
    turn: int
    speaker: str
    start: int
    end: int
    text: str
    kind: str = "claim"
    parent: int | None = None   # index of the claim this one is a stated reason for
    cue: str | None = None      # "rebut" or "agree" when the wording signals it
    hint: str | None = None     # text this turn quoted with ">" (the claim it answers)


def sentence_cue(sentence: str) -> str | None:
    s = sentence.lower().lstrip(" \"“'(")
    if REBUT_START.match(s):
        return "rebut"
    if AGREE_START.match(s):
        return "agree"
    return None


def stance_of(sentence: str) -> str | None:
    s = sentence.lower()
    if STANCE_REBUT.search(s):
        return "rebut"
    if STANCE_AGREE.search(s):
        return "rebut" if negations(s) % 2 else "agree"
    return None


def extract_heuristic(text: str, turns: list[Turn]) -> list[RawClaim]:
    lines = split_lines(text)
    out: list[RawClaim] = []
    for turn in turns:
        pending = None  # a bare "I disagree." colours the next claim in the turn
        hint = _quoted_text(text, turn, lines)
        for start, end in sentences(text, turn, lines):
            sentence = text[start:end]
            if sentence.endswith("?") or FILLER.match(sentence):
                continue
            toks = tokens(sentence)
            if len(toks) <= 2:
                stance = stance_of(sentence)
                if stance:
                    pending = stance
                    continue
                if len(toks) < 2:
                    continue
            if len(sentence.split()) < 3:
                continue
            cue, pending = pending or sentence_cue(sentence), None

            main_end, reason = end, None
            m = REASON.search(sentence)
            if m and len(tokens(sentence[:m.start()])) >= 2 and len(tokens(sentence[m.end():])) >= 2:
                main_end, reason = start + m.start(), (start + m.end(), end)
            main = text[start:main_end]
            out.append(RawClaim(turn.index, turn.speaker, start, main_end, main,
                                "evidence" if EVIDENCE.search(main) else "claim", None, cue, hint))
            if reason:
                rtext = text[reason[0]:reason[1]]
                out.append(RawClaim(turn.index, turn.speaker, reason[0], reason[1], rtext,
                                    "evidence" if EVIDENCE.search(rtext) else "claim", len(out) - 1))
    return out


def _quoted_text(text: str, turn: Turn, lines) -> str | None:
    quoted = []
    for start, end, _ in lines:
        if end <= turn.start or start >= turn.end:
            continue
        piece = text[max(start, turn.start):min(end, turn.end)].strip()
        if piece.startswith(">"):
            quoted.append(piece.lstrip("> ").strip())
    return " ".join(quoted) or None


# ---------------------------------------------------------------- LLM extraction

EXTRACT_SYSTEM = """You map arguments. You receive a transcript split into numbered turns.
Extract every atomic claim and every piece of evidence.

Rules:
- "quote" must be copied exactly from the turn, as one contiguous piece of text. Never paraphrase it.
- "claim" is something a speaker asserts or argues for. "evidence" is a fact, statistic, example or source offered as support.
- "summary" restates the quote neutrally in under 20 words, without changing its meaning. If the quote is negated, keep the negation.
- One idea per quote. Do not merge ideas from different turns.
- Skip greetings, questions, jokes and filler.
Return the result by calling submit_claims."""

EXTRACT_TOOL = {
    "name": "submit_claims",
    "description": "Submit the extracted claims and evidence.",
    "input_schema": {
        "type": "object",
        "properties": {"claims": {"type": "array", "items": {"type": "object", "properties": {
            "turn": {"type": "integer", "description": "Turn number as shown in the transcript"},
            "quote": {"type": "string"},
            "kind": {"type": "string", "enum": ["claim", "evidence"]},
            "summary": {"type": "string"},
        }, "required": ["turn", "quote", "kind", "summary"]}}},
        "required": ["claims"],
    },
}


def locate(text: str, turn: Turn, quote: str) -> tuple[int, int] | None:
    """Find the quote inside its turn, tolerating whitespace and case differences."""
    body = text[turn.start:turn.end]
    i = body.find(quote)
    if i >= 0:
        return turn.start + i, turn.start + i + len(quote)
    words = quote.split()
    if not words:
        return None
    m = re.search(r"\s+".join(re.escape(w) for w in words), body, re.I)
    return (turn.start + m.start(), turn.start + m.end()) if m else None


def extract_llm(text: str, turns: list[Turn], llm) -> tuple[list[RawClaim], list[str]]:
    transcript = "\n\n".join(f"Turn {t.index + 1} ({t.speaker}):\n{text[t.start:t.end]}" for t in turns)
    data = llm.tool_call(EXTRACT_SYSTEM, transcript, EXTRACT_TOOL, max_tokens=8000)
    out: list[RawClaim] = []
    dropped = 0
    for item in data.get("claims", []):
        try:
            turn = turns[int(item["turn"]) - 1]
            span = locate(text, turn, str(item["quote"]))
            kind = item["kind"] if item["kind"] in ("claim", "evidence") else "claim"
        except (KeyError, ValueError, TypeError, IndexError):
            dropped += 1
            continue
        if span is None or any(c.turn == turn.index and c.start == span[0] and c.end == span[1] for c in out):
            dropped += 1  # not a real quote from the source, so it cannot be anchored
            continue
        summary = str(item.get("summary") or "").strip() or text[span[0]:span[1]]
        out.append(RawClaim(turn.index, turn.speaker, span[0], span[1], summary[:300], kind))
    out.sort(key=lambda c: (c.turn, c.start))
    warnings = [f"{dropped} extracted item(s) were dropped because their quote was not found in the source."] if dropped else []
    return out, warnings
