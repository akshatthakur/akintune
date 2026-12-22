"""MusicBrainz facts for any list of artists: tags, country, decade, type and links to learned artists."""
import numpy as np, pandas as pd, scipy.sparse as sp

MIN_TAG = 15      # ignore tags used on fewer artists than this


def build(con, artists, learned, links=True):
    """Returns (facts, links, fact names) with one row per artist in `artists`, which may repeat."""
    con = con.cursor()
    con.register("want", pd.DataFrame({"a": artists, "r": np.arange(len(artists))}))
    con.register("known", pd.DataFrame({"a": learned, "c": np.arange(len(learned))}))
    n = len(artists)
    f = con.sql(f"""
        with tags as (
            select artist, 'tag:' || lower(t.name) as f, sum(votes) as v from artist_tag x join tag t on t.id = x.tag
            where votes > 0 group by 1, 2),
        common as (select f from tags join known on known.a = tags.artist group by f having count(*) >= {MIN_TAG}),
        idf as (select f, ln((select count(*) from known) / count(*)) as w from tags join known on known.a = tags.artist
                group by f)
        select r, f, (sqrt(least(v, 9)) * w)::float as v from tags join common using (f) join idf using (f)
            join want on want.a = tags.artist
        union all select r, 'country:' || coalesce(z.name, '?'), 1.0 from want join artist t on t.id = want.a
            left join area z on z.id = t.area
        union all select r, 'type:' || coalesce(t.type, 0), 1.0 from want join artist t on t.id = want.a
        union all select r, 'decade:' || coalesce((least(greatest(d.year, 1900), 2025) // 10 * 10)::varchar, '?'), 1.0
            from want left join debut d on d.a = want.a""").df()
    # Links: MusicBrainz relationships (member of, collaborated with, ...) and shared credits.
    e = con.sql("""
        with pairs as (
            select a, b from l_artist_artist union all select b, a from l_artist_artist
            union all select x.artist, y.artist from artist_credit_name x join artist_credit_name y
                on x.credit = y.credit and x.artist <> y.artist)
        select r, c, least(count(*), 5)::float as v from pairs p join want on want.a = p.a join known on known.a = p.b
        where p.a <> p.b group by 1, 2""").df() if links else pd.DataFrame({"r": [], "c": [], "v": []}).astype({"r": int, "c": int})
    names = pd.Index(sorted(f.f.unique()))
    F = sp.csr_matrix((f.v.astype(np.float32), (f.r, names.get_indexer(f.f))), (n, len(names)))
    tagcols = np.array([s.startswith("tag:") for s in names])
    norm = np.sqrt(np.asarray(F[:, tagcols].multiply(F[:, tagcols]).sum(1)).ravel())
    # Scale each artist's tags to unit length so heavily tagged artists don't dominate.
    d = f.f.str.startswith("tag:").to_numpy()
    v = f.v.to_numpy(np.float32).copy(); v[d] /= norm[f.r.to_numpy()[d]]
    F = sp.csr_matrix((v, (f.r, names.get_indexer(f.f))), (n, len(names)))
    N = sp.csr_matrix((e.v, (e.r, e.c)), (n, len(learned)), dtype=np.float32)
    N = sp.diags(1 / np.maximum(np.asarray(N.sum(1)).ravel(), 1e-9)).astype(np.float32) @ N
    return F, N.tocsr(), names


def align(F, names, target):
    """Reorder fact columns to match the ones a model was trained on; unknown facts are dropped."""
    at = target.get_indexer(names)
    keep = at >= 0
    C = F.tocoo(); m = keep[C.col]
    return sp.csr_matrix((C.data[m], (C.row[m], at[C.col[m]])), (F.shape[0], len(target)))


def for_works(con, kind, items, learned, listeners, artists):
    """Facts for albums or songs: the artist's facts, the album's own tags and decade, and links to learned
    items by the same artist, weighted by listeners. An item is never linked to itself."""
    con = con.cursor()
    con.register("w", pd.DataFrame({"i": items, "r": np.arange(len(items))}))
    con.register("k", pd.DataFrame({"i": learned, "c": np.arange(len(learned)), "n": listeners}))
    main = con.sql(f"""select r, coalesce(any_value(n.artist), -1) as a from w join {kind}_ids d on d.a = w.i
        left join artist_credit_name n on n.credit = d.credit and n.pos = 0 group by r order by r""").df()
    assert (main.r.to_numpy() == np.arange(len(items))).all()
    F, _, names = build(con, main.a.to_numpy(), artists, links=False)
    if kind == "album":
        x = con.sql("""select r, 'album:' || lower(t.name) as f, 1.0 as v from w join album_ids d on d.a = w.i
            join release_group_tag x on x.rg = d.raw join tag t on t.id = x.tag where votes > 0
            union all select r, 'out:' || (year // 10 * 10)::varchar, 1.0 from w join album_ids d on d.a = w.i
            join release_group_meta m on m.id = d.raw where year is not null""").df()
        extra = pd.Index(sorted(x.f.unique()))
        X = sp.csr_matrix((x.v.astype(np.float32), (x.r, extra.get_indexer(x.f))), (len(items), len(extra)))
        tags = np.array([s.startswith("album:") for s in extra])
        size = np.sqrt(np.maximum(np.asarray(X[:, tags].sum(1)).ravel(), 1))
        F, names = sp.hstack([F, sp.diags(1 / size).astype(np.float32) @ X]).tocsr(), names.append(extra)
    e = con.sql(f"""with known_by as (select k.c, k.n, k.i, n.artist from k join {kind}_ids d on d.a = k.i
            join artist_credit_name n on n.credit = d.credit),
        mine as (select w.r, w.i, n.artist from w join {kind}_ids d on d.a = w.i join artist_credit_name n on n.credit = d.credit)
        select r, c, any_value(n)::float as v from mine join known_by b using (artist) where mine.i <> b.i group by 1, 2""").df()
    N = sp.csr_matrix((e.v, (e.r, e.c)), (len(items), len(learned)), dtype=np.float32)
    return F, (sp.diags(1 / np.maximum(np.asarray(N.sum(1)).ravel(), 1e-9)).astype(np.float32) @ N).tocsr(), names


def common(F, names, least=MIN_TAG):
    """Drop facts seen on too few items to learn from."""
    keep = np.asarray((F > 0).sum(0)).ravel() >= least
    return F[:, keep], names[keep]
