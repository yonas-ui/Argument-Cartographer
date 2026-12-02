"""Decide how a later claim relates to an earlier one: rebuts, restates, supports, or unrelated.

The hard case is telling a rebuttal from a restatement. "Remote work does not boost
productivity" and "Remote work boosts productivity" share almost every word, so word
overlap alone would call them restatements. Overlap only says the claims are about the
same thing; polarity (negation, opposite words, "but"/"however") says whether they agree.
"""
from dataclasses import dataclass

from .extract import RawClaim
from .text import antonym_hits, negations, tokens

LABELS = ("rebuts", "supports", "restates", "unrelated")
MIN_SIM = 0.22          # below this two claims are about different things
MIN_SIM_WITH_CUE = 0.10  # "But ..." or "I disagree" makes a link plausible at lower overlap
RESTATE_SIM = 0.55
FLIP_SIM = 0.35         # a negation only signals disagreement if the claims are clearly about the same thing
SUPPORT_SIM = 0.40      # shared words alone are weak evidence of agreement, so demand a lot of overlap


@dataclass
class Pair:
    id: int
    newer: int  # claim indexes
    older: int
    sim: float
    hinted: bool = False  # the newer claim's turn quoted the older claim with ">"


def classify_pair(a: RawClaim, b: RawClaim, sim: float, hinted: bool = False) -> str:
    ta, tb = tokens(a.text), tokens(b.text)
    same_speaker = a.speaker == b.speaker
    cue = None if same_speaker else a.cue
    floor = MIN_SIM_WITH_CUE if (cue or hinted) else MIN_SIM
    if hinted and cue:
        floor = 0.0  # the writer quoted it and disagreed, so overlap in wording does not matter
    if sim < floor:
        return "unrelated"

    negation_differs = negations(a.text) % 2 != negations(b.text) % 2
    opposite_words = antonym_hits(ta, tb) > 0
    flipped = negation_differs != opposite_words  # a double flip ("not good" vs "bad") cancels out
    novelty = len(set(ta) - set(tb)) / max(1, len(set(ta)))
    near_duplicate = sim >= RESTATE_SIM or (sim >= 0.35 and novelty <= 0.3)

    if same_speaker:
        if flipped:
            return "unrelated"          # someone contradicting themselves is not a reply
        if near_duplicate:
            return "restates"
        return "supports" if sim >= 0.3 else "unrelated"
    if cue == "rebut":
        return "rebuts"
    if flipped:
        return "rebuts" if sim >= (MIN_SIM_WITH_CUE if hinted else FLIP_SIM) else "unrelated"
    if cue == "agree":
        return "restates" if sim >= 0.4 and novelty <= 0.5 else "supports"
    if near_duplicate:
        return "restates"
    if a.kind == "evidence":
        return "supports"
    return "supports" if sim >= SUPPORT_SIM else "unrelated"


def classify_heuristic(pairs: list[Pair], claims: list[RawClaim]) -> dict[int, str]:
    return {p.id: classify_pair(claims[p.newer], claims[p.older], p.sim, p.hinted) for p in pairs}


# ---------------------------------------------------------------- LLM classification

CLASSIFY_SYSTEM = """You judge how a NEWER claim relates to an EARLIER claim in a debate.

Labels:
- rebuts: the newer claim argues against, denies or undermines the earlier one. This includes the same topic asserted with the opposite meaning, and attacks on the earlier claim's evidence.
- restates: the newer claim says the same thing as the earlier one in different words, adding nothing new and not disagreeing.
- supports: the newer claim gives a reason or evidence for the earlier one, or agrees with it while adding something new.
- unrelated: they are about different points.

Important: "X does Y" versus "X does not Y" is a rebuttal, not a restatement, even though the wording is almost identical.
Judge only the meaning of the two claims. Return one label per pair by calling submit_judgments."""

CLASSIFY_TOOL = {
    "name": "submit_judgments",
    "description": "Submit one label for every pair.",
    "input_schema": {
        "type": "object",
        "properties": {"judgments": {"type": "array", "items": {"type": "object", "properties": {
            "id": {"type": "integer"},
            "label": {"type": "string", "enum": list(LABELS)},
        }, "required": ["id", "label"]}}},
        "required": ["judgments"],
    },
}
BATCH = 40


def classify_llm(pairs: list[Pair], claims: list[RawClaim], llm) -> tuple[dict[int, str], int]:
    """Returns the labels and how many pairs the model skipped (those fall back to the heuristic)."""
    labels: dict[int, str] = {}
    for i in range(0, len(pairs), BATCH):
        batch = pairs[i:i + BATCH]
        lines = [
            f"Pair {p.id}\n  EARLIER ({claims[p.older].speaker}): {claims[p.older].text}\n"
            f"  NEWER ({claims[p.newer].speaker}): {claims[p.newer].text}"
            for p in batch
        ]
        data = llm.tool_call(CLASSIFY_SYSTEM, "\n\n".join(lines), CLASSIFY_TOOL, max_tokens=4000)
        wanted = {p.id for p in batch}
        for item in data.get("judgments", []):
            try:
                if int(item["id"]) in wanted and item["label"] in LABELS:
                    labels[int(item["id"])] = item["label"]
            except (KeyError, ValueError, TypeError):
                continue
    missing = [p for p in pairs if p.id not in labels]
    labels.update(classify_heuristic(missing, claims))
    return labels, len(missing)
