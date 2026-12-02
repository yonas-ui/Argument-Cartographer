"""Turn pasted text into speaker turns and sentence spans, keeping character offsets."""
import re
from collections import Counter
from dataclasses import dataclass

LABEL = re.compile(
    r"^[ \t]*(?:\[[^\]\n]{1,12}\][ \t]*|\(\d{1,2}:\d{2}(?::\d{2})?\)[ \t]*)?"
    r"(?:\*\*)?([A-Za-z][\w.'\- ]{0,29}?)(?:\*\*)?[ \t]*:[ \t]+(\S.*)$"
)
NOT_SPEAKERS = {"note", "example", "source", "sources", "edit", "update", "tldr", "ps", "p.s", "link",
                "warning", "summary", "tip"}
ABBREVIATIONS = {"dr", "mr", "mrs", "ms", "vs", "etc", "inc", "prof", "st", "e.g", "i.e", "approx"}
BOUNDARY = re.compile(r"([.!?]+[\"')\]”]*)[ \t]+(?=[\"“(\[]?[A-Z0-9])")
BULLET = re.compile(r"^(?:[-*•]|\d+[.)])[ \t]+")


@dataclass
class Turn:
    index: int
    speaker: str
    start: int
    end: int


def split_lines(text: str) -> list[tuple[int, int, str]]:
    pos, out = 0, []
    for raw in text.split("\n"):
        line = raw.rstrip("\r")
        out.append((pos, pos + len(line), line))
        pos += len(raw) + 1
    return out


def parse_turns(text: str) -> list[Turn]:
    """Speaker turns from "Name: text" lines, or one turn per paragraph if there are no names."""
    lines = split_lines(text)
    found: dict[int, tuple[str, int]] = {}
    for i, (start, _, line) in enumerate(lines):
        m = LABEL.match(line)
        if m and m.group(1).strip().lower() not in NOT_SPEAKERS:
            found[i] = (m.group(1).strip(), start + m.start(2))

    counts = Counter(label.lower() for label, _ in found.values())
    nonblank = sum(1 for _, _, line in lines if line.strip())
    fully_labelled = nonblank > 0 and len(found) == nonblank
    speakers = {k for k, c in counts.items() if c >= 2 or fully_labelled}  # one-off "Note:" lines are just text
    if not speakers:
        return _paragraph_turns(lines)
    # In a transcript that already has recurring speakers, a name that speaks only once still counts
    # if it looks like a name and starts a paragraph (so "Reason being: ..." mid-paragraph does not).
    for i, (label, _) in sorted(found.items()):
        previous = lines[i - 1][2].strip() if i else ""
        starts_turn = i == 0 or not previous or (i - 1 in found and found[i - 1][0].lower() in speakers)
        if starts_turn and all(w[:1].isupper() for w in label.split()) and len(label.split()) <= 3:
            speakers.add(label.lower())

    casing: dict[str, str] = {}
    turns: list[Turn] = []
    current: Turn | None = None
    for i, (start, end, line) in enumerate(lines):
        if i in found and found[i][0].lower() in speakers:
            if current:
                turns.append(current)
            name = casing.setdefault(found[i][0].lower(), found[i][0])
            current = Turn(len(turns), name, found[i][1], end)
        elif line.strip():
            lead = start + len(line) - len(line.lstrip())
            if current is None:
                current = Turn(len(turns), "Unlabeled", lead, end)
            else:
                current.end = end
    if current:
        turns.append(current)
    return turns


def _paragraph_turns(lines) -> list[Turn]:
    turns: list[Turn] = []
    first = last = None
    for start, end, line in lines:
        if line.strip():
            if first is None:
                first = start + len(line) - len(line.lstrip())
            last = end
        elif first is not None:
            turns.append(Turn(len(turns), f"Comment {len(turns) + 1}", first, last))
            first = None
    if first is not None:
        turns.append(Turn(len(turns), f"Comment {len(turns) + 1}", first, last))
    return turns


def sentences(text: str, turn: Turn, lines) -> list[tuple[int, int]]:
    """Sentence spans inside a turn. Lines starting with ">" (quoted replies) are skipped."""
    blocks: list[list[int]] = []
    current = None
    for start, end, _ in lines:
        if end <= turn.start or start >= turn.end:
            continue
        s, e = max(start, turn.start), min(end, turn.end)
        piece = text[s:e].strip()
        if not piece or piece.startswith(">"):
            current = None
            continue
        if current is None:
            current = [s, e]
            blocks.append(current)
        else:
            current[1] = e

    spans = []
    for b_start, b_end in blocks:
        seg = text[b_start:b_end]
        last = 0
        cuts = []
        for m in BOUNDARY.finditer(seg):
            word = re.search(r"[A-Za-z.]+$", seg[last:m.start(1)])
            if m.group(1) == "." and word and word.group(0).lower().rstrip(".") in ABBREVIATIONS:
                continue
            cuts.append((last, m.end(1)))
            last = m.end()
        cuts.append((last, len(seg)))
        for a, b in cuts:
            while a < b and seg[a].isspace():
                a += 1
            while b > a and seg[b - 1].isspace():
                b -= 1
            bullet = BULLET.match(seg[a:b])
            if bullet:
                a += bullet.end()
            if b > a:
                spans.append((b_start + a, b_start + b))
    return spans
