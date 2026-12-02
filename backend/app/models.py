"""Data shapes shared by the REST API, the pipeline and the database."""
from typing import Literal

from pydantic import BaseModel, Field

MAX_CHARS = 50_000
MAX_CLAIMS = 400

Kind = Literal["claim", "evidence"]
LinkType = Literal["supports", "rebuts", "restates"]
Status = Literal["unanswered", "answered", "contested", "open", "evidence"]
Mode = Literal["auto", "offline", "llm"]


class AnalyzeRequest(BaseModel):
    title: str = Field("", max_length=120)
    text: str = Field(min_length=20, max_length=MAX_CHARS)
    mode: Mode = "auto"


class Turn(BaseModel):
    index: int
    speaker: str
    start: int  # character offsets into the original text
    end: int


class Claim(BaseModel):
    id: int
    turn: int
    speaker: str
    kind: Kind
    text: str                # short wording shown on the map
    quote_start: int         # exact source span, so the UI can highlight it
    quote_end: int
    status: Status = "unanswered"


class Link(BaseModel):
    """`source` is the later claim that replies to the earlier claim `target`."""
    source: int
    target: int
    type: LinkType
    score: float = Field(ge=0, le=1)  # similarity between the two claims


class Analysis(BaseModel):
    title: str
    text: str
    mode: Literal["offline", "llm", "mixed"]
    warnings: list[str] = Field(default_factory=list)
    turns: list[Turn]
    claims: list[Claim]
    links: list[Link]
    stats: dict


class Stored(Analysis):
    id: int
    created_at: str


class Summary(BaseModel):
    id: int
    title: str
    created_at: str
    claims: int
    unanswered: int
