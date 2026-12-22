"""Train the shipped model on every listener and write the files the browser loads.

The evaluation model stops at the end of 2025 and never sees the test listeners.
Once the numbers were final, this one was fitted on everything.
"""
import json
from pathlib import Path
import pandas as pd
from common import *
from model import *
import facts

LEARN_FROM, SHOW_FROM = 15, 3       # listeners needed to learn a vector, and to appear at all
WEB = Path(__file__).parent.parent / "web" / "public" / "model" / "artists"


def quantise(E):
    """8 bits per value, with one scale per artist."""
    s = np.abs(E).max(1) / 127
    s[s == 0] = 1
    return np.round(E / s[:, None]).astype(np.int8), s.astype(np.float32)


if __name__ == "__main__":
    con = connect()
    con.sql("""create temp table everyone as select u, a, coalesce(before, 0) + coalesce(after, 0) as n from ua
               qualify count(*) over (partition by u) >= 10 and row_number() over (partition by u order by n desc, a) <= 500""")
    con.sql("create temp table heard as select a, count(*)::int as listeners from everyone group by a")
    q = con.sql(f"""select h.a, listeners, t.name, coalesce(t.note, '') as note, t.gid, t.sort as sort, z.name as country, d.year
        from heard h join artist t on t.id = h.a left join area z on z.id = t.area left join debut d on d.a = h.a
        where listeners >= {SHOW_FROM} and t.name not in ('Various Artists', 'No Artist') order by listeners desc, h.a""").df()
    learned = (q.listeners >= LEARN_FROM).to_numpy()
    L = int(learned.sum())
    ids = q.a.to_numpy()
    con.register("items_df", pd.DataFrame({"a": ids[:L], "c": np.arange(L)}))
    d = con.sql("select dense_rank() over (order by u) - 1 as r, c, n from everyone join items_df using (a)").fetchnumpy()
    X = sp.csr_matrix((np.ones(len(d["r"]), np.float32), (d["r"], d["c"])), (d["r"].max() + 1, L))
    E, n = embed(X)
    F, N, names = facts.build(con, ids[:L], ids[:L])
    content = NewArtists(5, 1).fit(F, N, E)
    rest = q.iloc[L:]
    F2, N2, nm2 = facts.build(con, rest.a.to_numpy(), ids[:L])
    F2 = facts.align(F2, nm2, names)
    tagged = np.asarray(F2[:, [s.startswith("tag:") for s in names]].sum(1)).ravel() > 0
    keep = tagged                                  # only place an artist when there is a tag to go on
    V = content.predict(F2, N2)[keep]
    q = pd.concat([q.iloc[:L], rest[keep]]).reset_index(drop=True)
    E = np.vstack([E, V])
    print("listeners", X.shape[0], "learned", L, "placed from facts", len(V), "of", len(rest))

    con.register("cat", pd.DataFrame({"a": q.a, "i": np.arange(len(q))}))
    g = con.sql("""select i, t.name as genre from cat join artist_tag x on x.artist = cat.a join tag t on t.id = x.tag
        join genre on genre.name = t.name where votes > 0
        qualify row_number() over (partition by i order by votes desc, t.name) <= 3 order by i, votes desc, t.name""").df()
    genres = sorted(g.genre.unique()); gi = {x: i for i, x in enumerate(genres)}
    per = [[] for _ in range(len(q))]
    for i, x in zip(g.i, g.genre):
        per[i].append(gi[x])
    countries = sorted(q.country.dropna().unique()); ci = {c: i for i, c in enumerate(countries)}
    dup = q.name.str.lower().duplicated(keep=False)

    # Names in other scripts also get MusicBrainz's romanised sort name, so they can be typed on a Latin keyboard.
    def latin(name, sort):
        if any(ord(c) > 0x24F and c.isalpha() for c in name) and sort and sort != name:
            return " ".join(reversed(sort.split(", "))) if sort.count(", ") == 1 else sort
        return ""

    WEB.mkdir(parents=True, exist_ok=True)
    Q, s = quantise(E)
    Q.tofile(WEB / "vectors.bin"); s.tofile(WEB / "scales.bin")
    np.frombuffer(b"".join(bytes.fromhex(x.replace("-", "")) for x in q.gid), np.uint8).tofile(WEB / "ids.bin")
    (WEB / "catalog.json").write_text(json.dumps({
        "dim": DIM, "learned": L, "smooth": SMOOTH, "inPower": IN_POWER, "outPower": OUT_POWER,
        "listeners": int(X.shape[0]), "genres": genres, "countries": countries,
        "name": q.name.tolist(), "latin": [latin(a, b) for a, b in zip(q.name, q.sort)],
        "note": [x if y else "" for x, y in zip(q.note, dup)],
        "heard": q.listeners.tolist(), "genre": per,
        "country": [ci.get(c, -1) for c in q.country], "year": [int(y) if y == y and y else 0 for y in q.year.fillna(0)],
    }, ensure_ascii=False, separators=(",", ":")))

    # A fixture so the JavaScript can be tested against these exact numbers.
    R = Q.astype(np.float32) * s[:, None]
    fixture = []
    rng = np.random.default_rng(3)
    for k in (1, 3, 5, 10):
        p = rng.choice(3000, k, replace=False)
        z = (R[p].sum(0) @ R[:L].T) * out_scale(q.listeners[:L]); z[p] = -np.inf
        top = np.argsort(-z, kind="stable")[:20]
        fixture.append({"picks": p.tolist(), "top": top.tolist(), "score": [round(float(x), 5) for x in z[top]]})
    t = Path(__file__).parent.parent / "web" / "test"; t.mkdir(exist_ok=True)
    (t / "artists.json").write_text(json.dumps(fixture))
