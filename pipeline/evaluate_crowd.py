"""Test run for the "in common" list, on listeners that played no part in choosing its settings.

It suggests lesser-known artists than side A does, which makes for a harder test. So each
list is also compared with side A turned far enough toward obscure to be about as unknown.
"""
import json
from common import *
from model import *
from crowd import *
from evaluate import interval

SHOWN = 8

if __name__ == "__main__":
    con = connect(); ids, listeners, data = load(con)
    X = data["train"][1]; E, n = embed(X); crowd = Crowd(X, n); tests = make_cases(data["test"][1], seed=2)
    out = {}
    for k in (2, 3, 4):
        rows = {"In common": []}; groups = []
        for picks, rest in tests:
            p = picks[:k]; z, _, people = crowd.common(p)
            if people < ENOUGH:
                continue
            groups.append(people); target = np.union1d(rest, picks[k:]); u = E[p].sum(0) @ E.T
            lists = {"In common": np.argsort(-z, kind="stable")[:SHOWN]}
            for power in (.3, .4, .5, .6, .7, .8):
                s = u * (n + SMOOTH) ** (IN_POWER - power); s[p] = -np.inf
                lists[f"Side A, slider at {power}"] = np.argsort(-s, kind="stable")[:SHOWN]
            for m, top in lists.items():
                rows.setdefault(m, []).append((np.isin(top, target).mean(), np.log10(n[top]).mean()))
        out[k] = {"tests": len(groups), "of": len(tests), "typical_people": int(np.median(groups)),
                  "lists": {m: {"hits": interval(np.array(v)[:, 0]), "typical_listeners": round(10 ** np.array(v)[:, 1].mean())} for m, v in rows.items()}}
        print(k, json.dumps(out[k]), flush=True)
    path = Path(__file__).parent.parent / "results.json"
    report = json.loads(path.read_text()); report["in_common"] = out; path.write_text(json.dumps(report, indent=1))
