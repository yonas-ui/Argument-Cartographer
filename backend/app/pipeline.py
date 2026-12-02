"""Text in, argument map out."""
import logging

from .classify import Pair, classify_heuristic, classify_llm
from .extract import RawClaim, extract_heuristic, extract_llm
from .models import MAX_CLAIMS, Analysis, Claim, Link, Turn
from .parse import parse_turns
from .similarity import TfidfSpace
from .text import tokens

log = logging.getLogger("cartographer")
TOP_K = 3            # candidate earlier claims examined per claim
MIN_CANDIDATE_SIM = 0.08
MAX_LINKS_PER_CLAIM = 2
SECOND_LINK_SIM = 0.30  # a claim's second link must be clearly about the same thing


def analyze(text: str, title: str = "", llm=None) -> Analysis:
    warnings: list[str] = []
    turns = parse_turns(text)
    if not turns:
        raise ValueError("There is no text to analyze.")

    raws, extractor = None, "offline"
    if llm:
        try:
            raws, extra = extract_llm(text, turns, llm)
            warnings += extra
            extractor = "llm"
            if not raws:
                raws, extractor = None, "offline"
                warnings.append("The model found no claims, so the offline extractor was used.")
        except Exception:
            log.exception("LLM extraction failed")
            warnings.append("LLM extraction failed, so the offline extractor was used.")
    if raws is None:
        raws = extract_heuristic(text, turns)
    if not raws:
        raise ValueError("No claims were found. Try a longer text written in full sentences.")
    if len(raws) > MAX_CLAIMS:
        raise ValueError(f"Found {len(raws)} claims; the limit is {MAX_CLAIMS}. Paste a shorter text.")

    space = TfidfSpace([tokens(c.text) for c in raws])
    pairs = _candidate_pairs(raws, space)

    classifier = "offline"
    labels = None
    if llm and extractor == "llm" and pairs:
        try:
            labels, skipped = classify_llm(pairs, raws, llm)
            classifier = "llm"
            if skipped:
                warnings.append(f"The model skipped {skipped} pair(s); the offline rules judged those.")
        except Exception:
            log.exception("LLM classification failed")
            warnings.append("LLM relation judging failed, so the offline rules were used.")
    if labels is None:
        labels = classify_heuristic(pairs, raws)

    links = _build_links(raws, pairs, labels)
    claims = _statuses(raws, links, len(turns))
    mode = "offline" if extractor == classifier == "offline" else "llm" if extractor == classifier else "mixed"
    return Analysis(
        title=title.strip() or _default_title(text), text=text, mode=mode, warnings=warnings,
        turns=[Turn(index=t.index, speaker=t.speaker, start=t.start, end=t.end) for t in turns],
        claims=claims, links=links, stats=_stats(claims, links, turns),
    )


def _default_title(text: str) -> str:
    first = " ".join(text.split())[:60]
    return first + ("…" if len(" ".join(text.split())) > 60 else "")


def _quoted_target(raws: list[RawClaim], i: int) -> int | None:
    """The earlier claim a ">" quote points at: the one whose words cover most of the quote."""
    hint = set(tokens(raws[i].hint or ""))
    if not hint:
        return None
    best, best_cover = None, 0.6
    for j in range(i):
        if raws[j].turn == raws[i].turn:
            continue
        cover = len(hint & set(tokens(raws[j].text))) / len(hint)
        if cover >= best_cover:
            best, best_cover = j, cover
    return best


def _candidate_pairs(raws: list[RawClaim], space: TfidfSpace) -> list[Pair]:
    pairs: list[Pair] = []
    for i, claim in enumerate(raws):
        quoted = _quoted_target(raws, i)
        if quoted is not None:
            pairs.append(Pair(len(pairs), i, quoted, space.sim(i, quoted), hinted=True))
        scored = []
        for j in range(i):
            if claim.parent == j or j == quoted:
                continue  # already linked as a stated reason, or already paired through its quote
            sim = space.sim(i, j)
            if sim >= MIN_CANDIDATE_SIM:
                bonus = 0.05 if raws[j].speaker != claim.speaker else 0.0  # replies usually target someone else
                scored.append((sim + bonus, sim, j))
        for _, sim, j in sorted(scored, reverse=True)[:TOP_K]:
            pairs.append(Pair(len(pairs), i, j, sim))
    return pairs


def _build_links(raws: list[RawClaim], pairs: list[Pair], labels: dict[int, str]) -> list[Link]:
    links: dict[tuple[int, int], Link] = {}
    for i, claim in enumerate(raws):
        if claim.parent is not None:
            links[(i, claim.parent)] = Link(source=i, target=claim.parent, type="supports", score=1.0)

    per_claim: dict[int, int] = {}
    for p in sorted(pairs, key=lambda p: -p.sim):
        label = labels.get(p.id, "unrelated")
        taken = per_claim.get(p.newer, 0)
        if label == "unrelated" or taken >= MAX_LINKS_PER_CLAIM or (taken and p.sim < SECOND_LINK_SIM):
            continue
        if label == "rebuts" and raws[p.newer].speaker == raws[p.older].speaker:
            continue  # people do not rebut themselves
        if (p.newer, p.older) in links:
            continue
        links[(p.newer, p.older)] = Link(source=p.newer, target=p.older, type=label, score=round(p.sim, 3))
        per_claim[p.newer] = per_claim.get(p.newer, 0) + 1

    # Evidence that matched nothing still belongs to the claim it follows in the same turn.
    linked = {s for s, _ in links}
    for i, claim in enumerate(raws):
        if claim.kind == "evidence" and i not in linked and i > 0 and raws[i - 1].turn == claim.turn:
            links[(i, i - 1)] = Link(source=i, target=i - 1, type="supports", score=0.0)
    return sorted(links.values(), key=lambda l: (l.source, l.target))


def _statuses(raws: list[RawClaim], links: list[Link], n_turns: int) -> list[Claim]:
    """A claim is "unanswered" if nobody else ever replied to it, whether to agree or disagree."""
    replies: dict[int, list[Link]] = {}
    for link in links:
        if raws[link.source].speaker != raws[link.target].speaker:
            replies.setdefault(link.target, []).append(link)
    last_turn = n_turns - 1
    claims = []
    for i, r in enumerate(raws):
        got = replies.get(i, [])
        if r.kind == "evidence":
            status = "evidence"
        elif any(l.type == "rebuts" for l in got):
            status = "contested"
        elif got:
            status = "answered"
        elif r.turn == last_turn and n_turns > 1:
            status = "open"  # spoken last, so nobody had the chance to answer yet
        else:
            status = "unanswered"
        claims.append(Claim(id=i, turn=r.turn, speaker=r.speaker, kind=r.kind, text=r.text.strip(),
                            quote_start=r.start, quote_end=r.end, status=status))
    return claims


def _stats(claims: list[Claim], links: list[Link], turns) -> dict:
    only_claims = [c for c in claims if c.kind == "claim"]
    by_speaker: dict[str, int] = {}
    for c in only_claims:
        if c.status == "unanswered":
            by_speaker[c.speaker] = by_speaker.get(c.speaker, 0) + 1
    return {
        "turns": len(turns),
        "speakers": len({t.speaker for t in turns}),
        "claims": len(only_claims),
        "evidence": len(claims) - len(only_claims),
        "rebuttals": sum(l.type == "rebuts" for l in links),
        "restatements": sum(l.type == "restates" for l in links),
        "supports": sum(l.type == "supports" for l in links),
        "unanswered": sum(c.status == "unanswered" for c in only_claims),
        "open": sum(c.status == "open" for c in only_claims),
        "contested": sum(c.status == "contested" for c in only_claims),
        "answered": sum(c.status == "answered" for c in only_claims),
        "unanswered_by_speaker": by_speaker,
    }
