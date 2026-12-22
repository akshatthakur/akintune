"""Pick settings on the validation listeners only. The test listeners are never touched here."""
import itertools, json, time
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import numpy as np
from implicit.als import AlternatingLeastSquares
from common import *


def fit(X, factors, reg, alpha, iterations=12, seed=0):
    C = X.copy()
    C.data = 1 + alpha * np.log1p(C.data)
    m = AlternatingLeastSquares(factors=factors, regularization=reg, alpha=1.0, iterations=iterations,
                                random_state=seed, num_threads=2)
    m.fit(C, show_progress=False)
    return np.asarray(m.item_factors, dtype=np.float32)


def scorer(Y, weight, reg, shrink=0.0, logpop=None):
    gram = Y.T @ Y
    def score(batch):
        U = np.stack([fold_in(Y, gram, p, weight, reg) for p in batch])
        return U @ Y.T
    return score


if __name__ == "__main__":
    con = connect()
    ids, listeners, data = load(con)
    X = data["train"][1]
    cases = make_cases(data["valid"][1])
    print("train", X.shape, X.nnz, "valid cases", len(cases), flush=True)
    results = []
    grid = json.loads(sys.argv[1]) if len(sys.argv) > 1 else [[64, 10, 2]]
    for factors, reg, alpha in grid:
        t = time.time()
        Y = fit(X, factors, reg, alpha)
        for w, r in itertools.product((10, 30, 100), (10, 50, 200)):
            s = {k: evaluate(scorer(Y, w, r), cases, k, listeners)["ndcg"].mean() for k in (3, 10)}
            results.append((factors, reg, alpha, w, r, s[3], s[10]))
        best = max(results, key=lambda x: x[5] + x[6])
        print(factors, reg, alpha, f"{time.time() - t:.0f}s best so far", best, flush=True)
