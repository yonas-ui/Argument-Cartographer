"""Vector-space similarity between claims.

Each claim becomes a TF-IDF vector. To use neural sentence embeddings instead, replace
this class with anything that exposes `sim(i, j)` between two claim indexes.
"""
import math
from collections import Counter


class TfidfSpace:
    def __init__(self, docs: list[list[str]]):
        n = len(docs)
        df = Counter(t for d in docs for t in set(d))
        idf = {t: math.log((1 + n) / (1 + c)) + 1 for t, c in df.items()}
        self.vectors = []
        for d in docs:
            vec = {t: (1 + math.log(c)) * idf[t] for t, c in Counter(d).items()}
            norm = math.sqrt(sum(x * x for x in vec.values())) or 1.0
            self.vectors.append({t: x / norm for t, x in vec.items()})

    def sim(self, i: int, j: int) -> float:
        a, b = self.vectors[i], self.vectors[j]
        if len(a) > len(b):
            a, b = b, a
        return min(1.0, sum(x * b.get(t, 0.0) for t, x in a.items()))
