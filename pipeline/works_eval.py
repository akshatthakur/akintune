"""Evaluation for albums and songs, following the app's rules: nothing by an artist
you picked, and at most one item per artist in a list."""
from common import *


def load_works(con, kind):
    items = con.sql(f"select a, listeners from {kind}_items order by listeners desc, a").fetchnumpy()
    ids, listeners = np.asarray(items["a"]), np.asarray(items["listeners"])
    out = {}
    for split in ("train", "valid", "test"):
        d = con.sql(f"""select dense_rank() over (order by p.u) - 1 as r, p.u, i.c, p.n
            from {kind}_pre p join listeners l using (u)
            join (select a, row_number() over (order by listeners desc, a) - 1 as c from {kind}_items) i on i.a = p.a
            where l.split = '{split}'""").fetchnumpy()
        r, c, n = (np.asarray(d[k]) for k in ("r", "c", "n"))
        users = np.zeros(r.max() + 1, np.int64); users[r] = np.asarray(d["u"])
        out[split] = users, sp.csr_matrix((n.astype(np.float32), (r, c)), (len(users), len(ids)))
    return ids, listeners, out


def makers(con, kind, ids):
    """Main artist of each item, and every credited artist as a sparse item x artist matrix."""
    d = con.sql(f"select i.a, n.pos, n.artist from {kind}_ids i join artist_credit_name n on n.credit = i.credit").fetchnumpy()
    a, pos, artist = (np.asarray(d[k]) for k in ("a", "pos", "artist"))
    at = np.full(max(a.max(), ids.max()) + 1, -1); at[ids] = np.arange(len(ids))
    keep = at[a] >= 0; a, pos, artist = at[a[keep]], pos[keep], artist[keep]
    main = -np.arange(1, len(ids) + 1);        # a few credits no longer exist; treat each as its own artist
    main[a[pos == 0]] = artist[pos == 0]
    return main, sp.csr_matrix((np.ones(len(a), bool), (a, artist)))


def make_work_cases(plays, main, seed, favourites=60, targets=100):
    """Up to 10 picks by different artists from a listener's favourites, and the rest of their top 100."""
    rng = np.random.default_rng(seed)
    cases = []
    for u in range(plays.shape[0]):
        row = plays[u]
        ranked = row.indices[np.lexsort((row.indices, -row.data))]
        picks, seen = [], set()
        for i in rng.permutation(ranked[:favourites]):
            if main[i] not in seen and len(picks) < 10:
                picks.append(i); seen.add(main[i])
        if len(picks) == 10 and len(np.setdiff1d(main[ranked[:targets]], list(seen))) >= 5:
            cases.append((np.array(picks), np.setdiff1d(ranked[:targets], picks)))
    return cases


def evaluate_works(score, cases, k, listeners, main, credits):
    ndcg, pop, seen = [], [], set()
    disc = 1 / np.log2(np.arange(2, TOP + 2)); byartist = credits.tocsc(); logpop = np.log10(listeners)
    for start in range(0, len(cases), 128):
        batch = cases[start:start + 128]
        scores = np.array(score([c[0][:k] for c in batch]), dtype=np.float32)
        for row, (picks, target) in zip(scores, batch):
            out = np.unique(byartist[:, credits[picks[:k]].indices].indices)
            row[out] = -np.inf; row[picks] = -np.inf
            target = np.setdiff1d(target, out)
            for size in (500, 5000, len(row) - 1):
                pool = np.argpartition(-row, size)[:size]; pool = pool[np.argsort(-row[pool], kind="stable")]
                _, first = np.unique(main[pool], return_index=True)
                if len(first) >= TOP:
                    break
            top = pool[np.sort(first)[:TOP]]
            ideal = min(TOP, len(np.unique(main[target])))
            ndcg.append((np.isin(top, target) * disc).sum() / disc[:ideal].sum() if ideal else 0)
            pop.append(logpop[top].mean()); seen.update(top.tolist())
    return dict(ndcg=np.array(ndcg), coverage=len(seen) / len(listeners), listeners=float(10 ** np.mean(pop)))
