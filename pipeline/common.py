"""Data loading, the evaluation protocol and the scoring functions shared by every script."""
from pathlib import Path
import duckdb, numpy as np, scipy.sparse as sp

DATA = Path(__file__).parent.parent / "data"
TOP = 20
PICKS = (1, 3, 5, 10)


def connect():
    con = duckdb.connect(str(DATA / "work.duckdb"), read_only=True)
    con.sql("set memory_limit='2GB'; set threads=2")
    return con


def load(con):
    """Returns item ids, listener counts and a {split: (user ids, listener x item play counts)} dict."""
    items = con.sql("select a, listeners from items order by listeners desc, a").fetchnumpy()
    ids, listeners = np.asarray(items["a"]), np.asarray(items["listeners"])
    out = {}
    for split in ("train", "valid", "test"):
        d = con.sql(f"""select dense_rank() over (order by p.u) - 1 as r, p.u, i.c, p.n
            from pre p join listeners l using (u)
            join (select a, row_number() over (order by listeners desc, a) - 1 as c from items) i on i.a = p.a
            where l.split = '{split}'""").fetchnumpy()
        r, c, n = (np.asarray(d[k]) for k in ("r", "c", "n"))
        users = np.zeros(r.max() + 1, np.int64)
        users[r] = np.asarray(d["u"])
        out[split] = users, sp.csr_matrix((n.astype(np.float32), (r, c)), (len(users), len(ids)))
    return ids, listeners, out


def make_cases(plays, seed=1, favourites=30, targets=100):
    """For each unseen listener: up to 10 picks drawn from their favourites, and the rest of their top 100."""
    rng = np.random.default_rng(seed)
    cases = []
    for u in range(plays.shape[0]):
        row = plays[u]
        if row.nnz < 20:
            continue
        ranked = row.indices[np.lexsort((row.indices, -row.data))]
        picks = rng.permutation(ranked[:min(favourites, row.nnz - 10)])[:10]
        rest = np.setdiff1d(ranked[:targets], picks)
        cases.append((picks, rest))
    return cases


def metrics(top, target):
    hits = np.isin(top, target)
    ideal = min(len(target), TOP)
    disc = 1 / np.log2(np.arange(2, TOP + 2))
    return (hits * disc[:len(hits)]).sum() / disc[:ideal].sum(), hits.sum() / ideal


def evaluate(score, cases, k, listeners):
    """score(list of pick arrays) -> one row of item scores per listener."""
    ndcg, recall, seen, pop = [], [], set(), []
    logpop = np.log10(listeners)
    for start in range(0, len(cases), 256):
        batch = cases[start:start + 256]
        scores = np.array(score([c[0][:k] for c in batch]), dtype=np.float32)
        for row, (picks, target) in zip(scores, batch):
            row[picks[:k]] = -np.inf
            row[picks[k:]] = -np.inf      # later picks are not shown, but are not targets either
            top = np.argpartition(-row, TOP)[:TOP]
            top = top[np.argsort(-row[top])]
            n, r = metrics(top, target)
            ndcg.append(n); recall.append(r); seen.update(top.tolist()); pop.append(logpop[top].mean())
    return dict(ndcg=np.array(ndcg), recall=np.array(recall), coverage=len(seen) / len(listeners),
                listeners=float(10 ** np.mean(pop)))


def fold_in(Y, gram, picks, weight, reg):
    """Solve for a new listener's vector from their picks. The browser runs these same lines in JavaScript."""
    y = Y[picks]
    A = gram + weight * y.T @ y + reg * np.eye(Y.shape[1], dtype=np.float32)
    return np.linalg.solve(A, (1 + weight) * y.sum(0))
