"""Train the shipped album and song models on every listener and write the browser files."""
import json
from pathlib import Path
import pandas as pd
from works_eval import *
from model import *
from export import quantise
import facts

WEB = Path(__file__).parent.parent / "web"
# Listeners needed to learn an item, listeners needed to appear at all, and side B's limit per artist.
RULES = {"album": (15, 5, 5), "song": (30, 12, 2)}
MOST = {"album": 500, "song": 1000}


def main(con, kind):
    learn, show, per_artist = RULES[kind]
    # An album counts once 3 of its tracks were played before 2026, or 3 since.
    where = "" if kind == "song" else "where heard or since"
    con.sql(f"""create or replace temp table everyone as select u, a, before + after as n from {kind}_ua
        {where} qualify count(*) over (partition by u) >= 10
        and row_number() over (partition by u order by n desc, a) <= {MOST[kind]}""")
    q = con.sql(f"""with h as (select a, count(*)::int as listeners from everyone group by a having count(*) >= {show})
        select h.a, listeners, d.name, d.gid::varchar as gid, d.credit from h join {kind}_ids d using (a)
        where d.name is not null and d.credit in (select credit from artist_credit_name)
        order by listeners desc, h.a""").df()
    L = int((q.listeners >= learn).sum()); ids = q.a.to_numpy()
    con.register("items_df", pd.DataFrame({"a": ids[:L], "c": np.arange(L)}))
    d = con.sql("select dense_rank() over (order by u) - 1 as r, c from everyone join items_df using (a)").fetchnumpy()
    X = sp.csr_matrix((np.ones(len(d["r"]), np.float32), (d["r"], d["c"])), (d["r"].max() + 1, L))
    E, n = embed(X)
    arts = np.asarray(con.sql("select a from items order by listeners desc, a").fetchnumpy()["a"])
    F, N, names = facts.for_works(con, kind, ids[:L], ids[:L], n, arts); F, names = facts.common(F, names)
    content = NewArtists(20, 1).fit(F, N, E)
    rest = q.iloc[L:].copy()
    rest["main"] = makers(con, kind, rest.a.to_numpy())[0]
    rest = rest[rest.groupby("main").cumcount() < per_artist].drop(columns="main")
    F2, N2, nm = facts.for_works(con, kind, rest.a.to_numpy(), ids[:L], n, arts); F2 = facts.align(F2, nm, names)
    tag = np.array([s.startswith(("tag:", "album:")) for s in names])
    keep = (np.asarray(F2[:, tag].sum(1)).ravel() > 0) | (np.diff(N2.indptr) > 0)
    E = np.vstack([E, content.predict(F2, N2)[keep]])
    q = pd.concat([q.iloc[:L], rest[keep]]).reset_index(drop=True)
    print(kind, "listeners", X.shape[0], "learned", L, "placed", int(keep.sum()), "of", len(rest))

    con.register("cat", pd.DataFrame({"a": q.a, "i": np.arange(len(q)), "credit": q.credit}))
    who = con.sql("""select credit, string_agg(name || coalesce(joiner, ''), '' order by pos) as name, list(artist order by pos) as artists
        from artist_credit_name where credit in (select credit from cat) group by 1""").df()
    ci = {c: i for i, c in enumerate(who.credit)}; ai = {}
    people = [[ai.setdefault(int(a), len(ai)) for a in x] for x in who.artists]
    own = "select i, tag, votes, 1 as own from cat join album_ids d using (a) join release_group_tag x on x.rg = d.raw" if kind == "album" else None
    theirs = "select i, tag, votes, 0 as own from cat join artist_credit_name n on n.credit = cat.credit and n.pos = 0 join artist_tag x on x.artist = n.artist"
    g = con.sql(f"""with t as ({f'{own} union all ' if own else ''}{theirs}),
        named as (select t.i, t.votes, t.own, tag.name as genre from t join tag on tag.id = t.tag join genre on genre.name = tag.name where votes > 0)
        select i, genre from named qualify own = max(own) over (partition by i)
        and row_number() over (partition by i, own order by votes desc, genre) <= 3 order by i, votes desc, genre""").df()
    genres = sorted(g.genre.unique()); gi = {x: i for i, x in enumerate(genres)}; per = [[] for _ in range(len(q))]
    for i, x in zip(g.i, g.genre):
        per[i].append(gi[x])
    out = {"kind": f"{kind}s", "dim": DIM, "learned": L, "smooth": SMOOTH, "inPower": IN_POWER, "outPower": 0.3, "listeners": int(X.shape[0]),
           "genres": genres, "credits": who.name.tolist(), "people": people, "name": q.name.tolist(), "by": [ci[c] for c in q.credit],
           "heard": q.listeners.tolist(), "genre": per}
    if kind == "album":
        y = con.sql("select i, coalesce(any_value(year), 0) as y from cat join album_ids d using (a) left join release_group_meta m on m.id = d.raw group by i order by i").df()
        out["year"] = y.y.astype(int).tolist()
    folder = WEB / "public" / "model" / f"{kind}s"; folder.mkdir(parents=True, exist_ok=True)
    Q, s = quantise(E); Q.tofile(folder / "vectors.bin"); s.tofile(folder / "scales.bin")
    np.frombuffer(b"".join(bytes.fromhex(x.replace("-", "")) for x in q.gid), np.uint8).tofile(folder / "ids.bin")
    (folder / "catalog.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))

    # Fixture for the JavaScript test, following the app's rules.
    R = Q.astype(np.float32) * s[:, None]; rng = np.random.default_rng(3); fixture = []
    first = np.array([people[b][0] for b in out["by"]])
    for k in (1, 3, 10):
        p = rng.choice(3000, k, replace=False); banned = {a for i in p for a in people[out["by"][i]]}
        z = (R[p].sum(0) @ R[:L].T) * ((q.listeners.to_numpy()[:L] + SMOOTH) ** (IN_POWER - 0.3))
        z[[i for i in range(L) if banned & set(people[out["by"][i]])]] = -np.inf
        order = np.argsort(-z, kind="stable"); _, f = np.unique(first[order], return_index=True); top = order[np.sort(f)[:20]]
        fixture.append({"picks": p.tolist(), "top": top.tolist(), "score": [round(float(x), 5) for x in z[top]]})
    (WEB / "test" / f"{kind}s.json").write_text(json.dumps(fixture))


if __name__ == "__main__":
    con = connect()
    for kind in ("album", "song"):
        main(con, kind)
