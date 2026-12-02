import pytest
from fastapi.testclient import TestClient

from app import main
from app.classify import classify_pair
from app.extract import RawClaim, extract_heuristic, locate
from app.parse import parse_turns
from app.pipeline import analyze
from app.samples import SAMPLES
from app.similarity import TfidfSpace
from app.text import tokens

client = TestClient(main.app)


def verdict(newer: str, older: str, same_speaker=False, cue=None, newer_kind="claim") -> str:
    a = RawClaim(1, "A" if same_speaker else "B", 0, 0, newer, newer_kind, None, cue)
    b = RawClaim(0, "A", 0, 0, older)
    space = TfidfSpace([tokens(newer), tokens(older)])
    return classify_pair(a, b, space.sim(0, 1))


# ---- the hard part: rebuttal versus restatement ----------------------------------------------

def test_negation_is_a_rebuttal_not_a_restatement():
    assert verdict("Remote work does not boost productivity.", "Remote work boosts productivity.") == "rebuts"


def test_opposite_words_are_a_rebuttal():
    assert verdict("Remote work harms productivity.", "Remote work improves productivity.") == "rebuts"
    assert verdict("The new policy makes housing cheaper.", "The new policy makes housing expensive.") == "rebuts"


def test_double_negative_is_not_a_rebuttal():
    assert verdict("The plan is not bad.", "The plan is good.") != "rebuts"


def test_same_claim_in_other_words_is_a_restatement():
    assert verdict("Remote work makes teams more productive.", "Remote work makes teams more productive!") == "restates"


def test_repeating_yourself_is_a_restatement_but_never_a_rebuttal():
    assert verdict("Remote work makes teams more productive.", "Remote work makes teams more productive.", same_speaker=True) == "restates"
    assert verdict("Remote work does not make teams more productive.", "Remote work makes teams more productive.", same_speaker=True) == "unrelated"


def test_but_cue_turns_a_related_claim_into_a_rebuttal():
    assert verdict("But the study only covered call center workers.", "A study found remote workers were 13% more productive.", cue="rebut") == "rebuts"


def test_shared_words_alone_do_not_create_agreement():
    assert verdict("The bike lanes are bad for business.", "The new bike lanes have made downtown much safer.") == "unrelated"


def test_negation_between_unrelated_claims_is_ignored():
    assert verdict("Remote work also saves companies money.", "Remote work does not make teams more productive.") == "unrelated"


# ---- parsing ------------------------------------------------------------------------------------

def test_speaker_turns_with_timestamps_and_offsets():
    text = SAMPLES[2]["text"]
    turns = parse_turns(text)
    assert [t.speaker for t in turns][:3] == ["Priya", "Tom", "Lena"]
    assert text[turns[0].start:turns[0].end].startswith("We should launch")


def test_one_off_labels_are_plain_text_not_speakers():
    text = "Ann: I think the plan works.\n\nNote: this is a draft.\n\nBob: I think the plan fails.\n\nAnn: It works."
    assert {t.speaker for t in parse_turns(text)} == {"Ann", "Bob"}


def test_unnamed_paragraphs_become_separate_comments():
    turns = parse_turns("First comment here.\n\nSecond comment here.\n\nThird.")
    assert [t.speaker for t in turns] == ["Comment 1", "Comment 2", "Comment 3"]


def test_quoted_lines_are_not_extracted_as_claims():
    text = "> The sky is green and everyone knows it.\nThat is wrong. The sky is blue because of scattering."
    claims = extract_heuristic(text, parse_turns(text))
    assert all("green" not in c.text for c in claims)


# ---- whole pipeline -----------------------------------------------------------------------------

@pytest.mark.parametrize("sample", SAMPLES, ids=lambda s: s["name"])
def test_quotes_point_at_the_real_source_text(sample):
    result = analyze(sample["text"])
    assert result.claims
    for c in result.claims:
        assert sample["text"][c.quote_start:c.quote_end].strip()
    for l in result.links:
        assert l.source > l.target  # replies always come after what they answer


def test_debate_finds_rebuttals_and_unanswered_points():
    result = analyze(SAMPLES[0]["text"])
    by_text = {c.text: c for c in result.claims}
    assert by_text["Remote work does not make teams more productive"].status == "contested"
    assert by_text["Junior employees learn much more slowly without in-person mentoring."].status == "unanswered"
    assert any(l.type == "rebuts" for l in result.links)
    assert any(l.type == "restates" for l in result.links)
    assert result.stats["unanswered"] >= 3


def test_last_turn_claims_are_open_not_unanswered():
    result = analyze(SAMPLES[0]["text"])
    last = max(c.turn for c in result.claims)
    assert all(c.status == "open" for c in result.claims if c.turn == last and c.kind == "claim")


def test_quote_reply_links_to_the_quoted_claim():
    result = analyze(SAMPLES[1]["text"])
    claims = {c.id: c for c in result.claims}
    rebuttal = next(l for l in result.links if l.type == "rebuts")
    assert "30%" in claims[rebuttal.target].text and claims[rebuttal.source].speaker == "Comment 2"


def test_empty_input_is_rejected():
    with pytest.raises(ValueError):
        analyze("Hmm? Ok. Yes.")


# ---- LLM path, with a fake model ------------------------------------------------------------------

class FakeLLM:
    def __init__(self, extraction, judgments=None, fail_on=None):
        self.extraction, self.judgments, self.fail_on = extraction, judgments, fail_on

    def tool_call(self, system, user, tool, max_tokens=4000):
        if tool["name"] == self.fail_on:
            raise RuntimeError("boom")
        if tool["name"] == "submit_claims":
            return {"claims": self.extraction}
        return {"judgments": self.judgments(user)}


TEXT = "Ann: Cities should ban cars downtown.\nBob: Banning cars downtown would hurt local shops badly.\nAnn: Cities should ban cars downtown, whatever you say."


def test_llm_results_are_used_and_fabricated_quotes_are_dropped():
    extraction = [
        {"turn": 1, "quote": "Cities should ban cars downtown", "kind": "claim", "summary": "Ban cars downtown"},
        {"turn": 2, "quote": "Banning cars downtown would hurt local shops", "kind": "claim", "summary": "A ban hurts shops"},
        {"turn": 2, "quote": "This sentence was never said", "kind": "claim", "summary": "invented"},
    ]
    llm = FakeLLM(extraction, lambda user: [{"id": 0, "label": "rebuts"}])
    result = analyze(TEXT, "t", llm)
    assert result.mode == "llm"
    assert [c.text for c in result.claims] == ["Ban cars downtown", "A ban hurts shops"]
    assert any("dropped" in w for w in result.warnings)
    assert [(l.source, l.target, l.type) for l in result.links] == [(1, 0, "rebuts")]
    assert TEXT[result.claims[1].quote_start:result.claims[1].quote_end] == "Banning cars downtown would hurt local shops"


def test_llm_failure_falls_back_to_offline_with_a_warning():
    result = analyze(SAMPLES[0]["text"], "t", FakeLLM([], fail_on="submit_claims"))
    assert result.mode == "offline" and result.claims
    assert any("failed" in w for w in result.warnings)


def test_judging_failure_keeps_llm_claims_but_uses_offline_rules():
    extraction = [{"turn": 1, "quote": "Cities should ban cars downtown", "kind": "claim", "summary": "Ban cars"},
                  {"turn": 3, "quote": "Cities should ban cars downtown, whatever you say", "kind": "claim", "summary": "Ban cars downtown"}]
    result = analyze(TEXT, "t", FakeLLM(extraction, fail_on="submit_judgments"))
    assert result.mode == "mixed"


def test_locate_tolerates_whitespace_and_case():
    turn = parse_turns("Ann: Hello   there,\nfriend of mine.\nBob: ok sure.\nAnn: fine.")[0]
    text = "Ann: Hello   there,\nfriend of mine.\nBob: ok sure.\nAnn: fine."
    start, end = locate(text, turn, "hello there, friend")
    assert text[start:end].lower().split() == ["hello", "there,", "friend"]


# ---- API ----------------------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("CARTOGRAPHER_DB", str(tmp_path / "t.db"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


def test_analysis_crud():
    created = client.post("/api/analyses", json={"title": "Debate", "text": SAMPLES[0]["text"]})
    assert created.status_code == 201
    body = created.json()
    assert body["mode"] == "offline" and body["claims"] and body["id"]
    assert client.get(f"/api/analyses/{body['id']}").json()["title"] == "Debate"
    listing = client.get("/api/analyses").json()
    assert listing[0]["claims"] == body["stats"]["claims"]
    assert client.delete(f"/api/analyses/{body['id']}").status_code == 204
    assert client.get(f"/api/analyses/{body['id']}").status_code == 404


def test_validation_errors():
    assert client.post("/api/analyses", json={"text": "short"}).status_code == 422
    assert client.post("/api/analyses", json={"text": "x" * 60_000}).status_code == 422
    assert client.post("/api/analyses", json={"text": "Hmm? Ok. Yes. Sure. Fine. Right. Okay."}).status_code == 422


def test_llm_mode_without_a_key_is_a_clear_error():
    r = client.post("/api/analyses", json={"text": SAMPLES[0]["text"], "mode": "llm"})
    assert r.status_code == 400 and "ANTHROPIC_API_KEY" in r.json()["detail"]
    assert client.get("/api/capabilities").json()["llm"] is False


def test_samples_endpoint():
    assert len(client.get("/api/samples").json()) == 3


def test_capabilities_reports_llm_when_a_key_is_configured(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
    body = client.get("/api/capabilities").json()
    assert body["llm"] is True and "sk-test" not in str(body)
