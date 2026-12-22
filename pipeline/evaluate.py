"""Final comparison on listeners and music that played no part in training or tuning."""
import json, sys
import pandas as pd
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent / "experiments"))
from common import *
from model import *
import baselines, facts
import tune


def interval(x, y=None, draws=2000):
    """Mean and 95% bootstrap interval over listeners; with y, of the paired difference x - y."""
    v = x if y is None else x - y
    idx = np.random.default_rng(0).integers(0, len(v), (draws, len(v)))
    lo, hi = np.percentile(v[idx].mean(1), [2.5, 97.5])
    return [round(float(q), 4) for q in (v.mean(), lo, hi)]


def tag_scorer(F, names):
    T = F[:, [s.startswith("tag:") for s in names]].tocsr()
    return lambda batch: np.stack([np.asarray((T @ T[p].sum(0).T)).ravel() for p in map(np.asarray, batch)])


if __name__ == "__main__":
    con = connect()
    ids, listeners, data = load(con)
    X = data["train"][1]
    cases = make_cases(data["test"][1], seed=2)
    E, n = embed(X); g = out_scale(n)
    F, N, names = facts.build(con, ids, ids)
    report = {"train_listeners": int(X.shape[0]), "test_listeners": len(cases), "artists": int(X.shape[1]),
              "pairs": int(X.nnz), "new_listeners": {}, "gap": {}}

    Y = tune.fit(X, 192, 100, 1)
    methods = {
        "Akin Tune": scorer(E, g),
        "Audience similarity": baselines.item_similarity(X, 0, .3),
        "Matrix factorization": tune.scorer(Y, 100, 200),
        "Tags only": tag_scorer(F, names),
        "Most popular": baselines.popularity(listeners),
    }
    raw = {}
    for name, s in methods.items():
        for k in PICKS:
            r = evaluate(s, cases, k, listeners)
            raw[name, k] = r["ndcg"]
            report["new_listeners"].setdefault(name, {})[k] = dict(
                ndcg=interval(r["ndcg"]), recall=interval(r["recall"]), coverage=round(r["coverage"], 4),
                typical_listeners=round(r["listeners"]))
        print(name, {k: v["ndcg"] for k, v in report["new_listeners"][name].items()}, flush=True)
    for name in list(methods)[1:]:
        report["gap"][name] = {k: interval(raw["Akin Tune", k], raw[name, k]) for k in PICKS}
    print("gaps", json.dumps(report["gap"]), flush=True)

    # --- What the familiar-to-obscure slider costs, with 5 picks ---
    report["slider"] = []
    for power in (0, .1, .15, .2, .3, .4, .5, .6, .7, .8):
        r = evaluate(scorer(E, ((n + SMOOTH) ** (IN_POWER - power)).astype(np.float32)), cases, 5, listeners)
        report["slider"].append(dict(power=power, ndcg=round(float(r["ndcg"].mean()), 4),
                                     coverage=round(r["coverage"], 4), typical_listeners=round(r["listeners"])))
        print(report["slider"][-1], flush=True)

    # --- Artists the model never learned ---
    content = NewArtists(5, 1).fit(F, N, E)
    pools = {
        "2026 debuts": ("""select ua.a from ua join debut d on d.a = ua.a where d.year >= 2026
                           group by ua.a having sum(before) = 0 and sum(after) > 0 order by 1""", "after",
                        "('train','valid','test')"),
        "Obscure artists": ("""select p.a from pre p join listeners l using (u) where l.split = 'train'
                               and p.a not in (select a from items) group by p.a having count(*) between 3 and 9
                               order by 1""", "before", "('test')"),
    }
    tagcol = np.array([s.startswith("tag:") for s in names])
    rng = np.random.default_rng(0)
    for pool, (sql, column, splits) in pools.items():
        cand = np.asarray(con.sql(sql).fetchnumpy()["a"])
        Fc, Nc, nc = facts.build(con, cand, ids); Fc = facts.align(Fc, nc, names)
        known = (np.asarray(Fc[:, tagcol].sum(1)).ravel() > 0) | (np.diff(Nc.indptr) > 0)
        V = content.predict(Fc, Nc)
        con.register("cand", pd.DataFrame({"a": cand, "i": np.arange(len(cand))}))
        d = con.sql(f"""select ua.u, i from ua join cand using (a) join listeners l on l.u = ua.u
                        where ua.{column} > 0 and l.split in {splits}""").df()
        wanted = d.groupby("u").i.apply(np.array).to_dict()
        T, Tc = F[:, tagcol].tocsr(), Fc[:, tagcol].tocsr()
        for label, mask in (("all", np.ones(len(cand), bool)), ("with facts", known)):
            res = {"Akin Tune": [], "Tags only": [], "Random order": []}
            for split in ("train", "valid", "test"):
                users, plays = data[split]
                for r, u in enumerate(users):
                    if u not in wanted or plays[r].nnz < 10:
                        continue
                    target = wanted[u][mask[wanted[u]]]
                    if not len(target):
                        continue
                    row = plays[r]
                    top = row.indices[np.argsort(-row.data, kind="stable")[:10]]
                    s1 = V @ E[top].sum(0)
                    s2 = np.asarray(Tc @ T[top].sum(0).T).ravel() + 1e-6 * rng.random(len(cand))
                    for m, s in (("Akin Tune", s1), ("Tags only", s2), ("Random order", rng.random(len(cand)))):
                        s = np.where(mask, s, -np.inf)
                        best = np.argpartition(-s, TOP)[:TOP]
                        res[m].append(metrics(best[np.argsort(-s[best])], target)[0])
            res = {m: np.array(v) for m, v in res.items()}
            out = {"artists": int(mask.sum()), "listeners": len(res["Akin Tune"]),
                   "ndcg": {m: interval(v) for m, v in res.items()},
                   "gap_vs_tags": interval(res["Akin Tune"], res["Tags only"])}
            report.setdefault("new_music", {}).setdefault(pool, {})[label] = out
            print(pool, label, json.dumps(out), flush=True)
    (Path(__file__).parent.parent / "results.json").write_text(json.dumps(report, indent=1))
