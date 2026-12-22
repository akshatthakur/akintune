"""Test run for albums and songs, at the slider setting the app opens with.

The settings are the ones chosen for artists. On validation listeners nothing else
in a small search was clearly better.
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent / "experiments"))
import pandas as pd
from works_eval import *
from model import *
from evaluate import interval
import baselines, facts, tune

DEFAULT = 0.3


def scale(n, power=DEFAULT):
    return ((np.asarray(n) + SMOOTH) ** (IN_POWER - power)).astype(np.float32)


def shortcut(EA, na, at, listeners):
    """Skip the album or song model: rank artists with the artist model, then take each one's best known item."""
    g, best = scale(na), np.log(listeners).astype(np.float32)
    def score(batch):
        out = []
        for p in batch:
            q = at[p]; q = q[q >= 0]
            s = (EA[q].sum(0) @ EA.T) * g
            out.append(np.where(at >= 0, s[at], -9) * 1e3 + best)
        return np.stack(out)
    return score


if __name__ == "__main__":
    con = connect()
    arts, _, ad = load(con)
    EA, na = embed(ad["train"][1]); where = {a: i for i, a in enumerate(arts)}
    path = Path(__file__).parent.parent / "results.json"
    report = json.loads(path.read_text())
    for kind in ("album", "song"):
        ids, listeners, data = load_works(con, kind)
        X = data["train"][1]; main, credits = makers(con, kind, ids)
        cases = make_work_cases(data["test"][1], main, seed=2)
        E, n = embed(X); at = np.array([where.get(a, -1) for a in main])
        out = report[f"{kind}s"] = {"items": len(ids), "train_listeners": X.shape[0], "test_listeners": len(cases), "new_listeners": {}, "gap": {}}
        Y = tune.fit(X, 192, 100, 1)
        methods = {"Akin Tune": scorer(E, scale(n)), "Similarity": baselines.item_similarity(X, 0, .3),
                   "Matrix factorization": tune.scorer(Y, 100, 200), "Artist model": shortcut(EA, na, at, listeners),
                   "Most popular": baselines.popularity(listeners)}
        raw = {}
        for name, s in methods.items():
            for k in PICKS:
                r = evaluate_works(s, cases, k, listeners, main, credits); raw[name, k] = r["ndcg"]
                out["new_listeners"].setdefault(name, {})[k] = dict(ndcg=interval(r["ndcg"]), coverage=round(r["coverage"], 4), typical_listeners=round(r["listeners"]))
            print(kind, name, {k: v["ndcg"][0] for k, v in out["new_listeners"][name].items()}, flush=True)
        for name in list(methods)[1:]:
            out["gap"][name] = {k: interval(raw["Akin Tune", k], raw[name, k]) for k in PICKS}
        print(json.dumps(out["gap"]), flush=True)

        # Side B: items with too few listeners to learn.
        F, N, names = facts.for_works(con, kind, ids, ids, listeners, arts); F, names = facts.common(F, names)
        content = NewArtists(20, 1).fit(F, N, E)
        low, high = 3, (9 if kind == "album" else 14)
        pools = {"obscure": (f"""select p.a from {kind}_pre p join listeners l using (u) where l.split = 'train'
                 and p.a not in (select a from {kind}_items) group by p.a having count(*) between {low} and {high} order by 1""", "heard", "('test')")}
        if kind == "album":
            pools["2026 releases"] = ("""select ua.a from album_ua ua join album_ids d using (a) join release_group_meta m on m.id = d.raw
                where m.year >= 2026 group by ua.a having sum(before) = 0 and bool_or(since) order by 1""", "since", "('train','valid','test')")
        tag = np.array([s.startswith(("tag:", "album:")) for s in names]); T = F[:, tag].tocsr()
        for pool, (sql, column, splits) in pools.items():
            cand = np.asarray(con.sql(sql).fetchnumpy()["a"])
            Fc, Nc, nc = facts.for_works(con, kind, cand, ids, listeners, arts); Fc = facts.align(Fc, nc, names)
            V, Tc = content.predict(Fc, Nc), Fc[:, tag].tocsr()
            mc, cc = makers(con, kind, cand)
            con.register("cand", pd.DataFrame({"a": cand, "i": np.arange(len(cand))}))
            wanted = con.sql(f"""select t.u, i from {kind}_ua t join cand using (a) join listeners l on l.u = t.u
                where t.{column} and l.split in {splits}""").df().groupby("u").i.apply(np.array).to_dict()
            rng = np.random.default_rng(0); res = {"Akin Tune": [], "Tags only": [], "Random order": []}
            disc = 1 / np.log2(np.arange(2, TOP + 2))
            for split in data:
                users, plays = data[split]
                for r, u in enumerate(users):
                    if u not in wanted or plays[r].nnz < 10:
                        continue
                    row = plays[r]; ranked = row.indices[np.argsort(-row.data, kind="stable")]
                    _, first = np.unique(main[ranked], return_index=True); top = ranked[np.sort(first)[:10]]
                    out_ = np.isin(mc, main[top]); target = wanted[u][~out_[wanted[u]]]
                    if len(top) < 10 or not len(target):
                        continue
                    for m, s in (("Akin Tune", V @ E[top].sum(0)), ("Tags only", np.asarray(Tc @ T[top].sum(0).T).ravel() + 1e-6 * rng.random(len(cand))), ("Random order", rng.random(len(cand)))):
                        s = np.where(out_, -np.inf, s); p = np.argpartition(-s, 400)[:400]; p = p[np.argsort(-s[p])]
                        _, f = np.unique(mc[p], return_index=True); best = p[np.sort(f)[:TOP]]
                        ideal = min(TOP, len(np.unique(mc[target])))
                        res[m].append((np.isin(best, target) * disc[:len(best)]).sum() / disc[:ideal].sum())
            res = {m: np.array(v) for m, v in res.items()}
            o = out.setdefault("unheard", {})[pool] = {"items": len(cand), "listeners": len(res["Akin Tune"]), "ndcg": {m: interval(v) for m, v in res.items()},
                "gap_vs_tags": interval(res["Akin Tune"], res["Tags only"])}
            print(kind, pool, json.dumps(o), flush=True)
    path.write_text(json.dumps(report, indent=1))
