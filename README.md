# 🧭 Argument Cartographer

Paste a debate, a comment thread or a meeting transcript. Get a **map of claims, evidence and rebuttals**, with every point that nobody answered glowing amber. Click any claim to see its exact source quote.

Built with **React** (React Flow) and **FastAPI**.

## What it does

- **Claim extraction.** Splits the text into claims and evidence, each anchored to the exact characters of the original.
- **Argument graph.** One lane per speaker, time running downwards. Arrows show who **rebuts**, **supports** or **restates** whom.
- **Unanswered detection.** A claim is *unanswered* if nobody else ever replied to it, whether to agree or disagree. Claims in the final turn are marked *last word*, because nobody has had a chance to answer yet.
- **Source quotes.** Click a claim to highlight it, and everything linked to it, in the full text.
- **Saved maps** in SQLite, JSON export, filters for unanswered points and restatements.

## Rebuttal or restatement?

This is the hard part. "Remote work does **not** boost productivity" and "Remote work boosts productivity" share almost every word, so similarity alone calls them the same claim. The app separates two questions:

1. **Are they about the same thing?** TF-IDF vector similarity between claims finds candidate pairs.
2. **Do they agree?** Polarity decides: negation parity, opposite words (improve/harm, cheap/expensive), and discourse cues such as "But…" or "I disagree".

| Same topic? | Same polarity? | Result |
|---|---|---|
| very close wording | yes | **restates** |
| yes | no | **rebuts** |
| yes, plus new evidence | yes | **supports** |
| only a few shared words | any | no link (shared words alone are not agreement) |

Two safeguards: a person repeating themselves is a restatement, never a rebuttal, and nobody rebuts themselves. In Claude mode the model judges each candidate pair with the same definitions.

## Two engines

| | Offline (default without a key) | Claude (with `ANTHROPIC_API_KEY`) |
|---|---|---|
| Extraction | Sentence rules, "because" clauses become reasons | Model extracts claims and verbatim quotes |
| Relations | Rules described above | Model labels candidate pairs |
| Quality | Rough. Misses implicit disagreement | Much better |
| Privacy | Nothing leaves your machine | Text is sent to the Anthropic API |

Quotes from the model are **verified against the source**. If a quote is not found in the text, that item is dropped and a warning is shown, so every card is anchored to real text. If an LLM call fails, the app falls back to the offline engine and says so.

## Run it (two terminals)

Needs Python 3.10+ and Node.js 22.12+.

```bash
# 1. Backend
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...     # optional, enables Claude mode
uvicorn app.main:app --reload --port 8000

# 2. Frontend
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 and pick an example. API docs: http://127.0.0.1:8000/docs. Run the tests with `pytest` in `backend`.

## Input formats

- **Speaker labels:** `Maya: text`, `[00:12] Maya: text`, `**Maya**: text`. Continuation lines belong to the same speaker.
- **Comment threads:** with no labels, each paragraph is treated as a separate commenter (`Comment 1`, `Comment 2`…).
- **Quoted replies:** lines starting with `>` are not extracted as claims. They tell the app which earlier claim the reply targets.

## Structure

```
backend/app/
  main.py        REST API
  pipeline.py    text -> turns -> claims -> candidate pairs -> links -> statuses
  parse.py       speaker turns and sentence spans, with character offsets
  extract.py     offline and LLM claim extraction, quote verification
  similarity.py  TF-IDF vectors
  classify.py    rebuts / supports / restates (rules and LLM)
  llm.py         Anthropic wrapper (structured output through tool calls)
  storage.py     SQLite
frontend/src/
  App.jsx, graph.js     layout and state
  components/           claim cards, detail panel, source text, input panel
```

## API

| Method | Path | |
|---|---|---|
| POST | `/api/analyses` | Analyze text (`title`, `text`, `mode`: auto, offline, llm) and save |
| GET | `/api/analyses`, `/api/analyses/{id}` | List and fetch saved maps |
| DELETE | `/api/analyses/{id}` | Delete |
| GET | `/api/capabilities` | Whether Claude mode is available |
| GET | `/api/samples` | Example transcripts |

Limits: 50,000 characters and 400 claims per text.

## Configuration

| Variable | Default |
|---|---|
| `ANTHROPIC_API_KEY` | unset (offline only) |
| `ARGUMENT_MODEL` | `claude-sonnet-5-5` |
| `CARTOGRAPHER_DB` | `cartographer.db` |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` |
| `VITE_API_URL` | same origin (dev proxy) |

## Limitations

- The offline engine only sees wording. It catches negation, opposite words and cues like "but", and misses disagreement that needs real understanding ("March is too early" versus "launch in March").
- Similarity uses TF-IDF vectors, not neural sentence embeddings. `similarity.py` is the one place to swap them in.
- A reply that answers a point without sharing words with it will not be linked, so that point shows as unanswered.
- In unlabeled threads each paragraph is a different person, which is wrong when someone posts twice.
- No authentication. Add it before hosting this publicly, since anyone could read saved maps and spend your API credit.

## Ideas to extend

Neural embeddings, per-speaker "dropped points" report, shareable read-only links, merging repeated claims into one node, importing Reddit and GitHub threads by URL.
