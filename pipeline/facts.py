"""MusicBrainz facts for any list of artists: tags, country, decade, type and links to learned artists."""
import numpy as np, pandas as pd, scipy.sparse as sp

MIN_TAG = 15      # ignore tags used on fewer artists than this


def build(con, artists, learned):
    """Returns (facts, links, fact names) with one row per artist in `artists`."""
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
        where p.a <> p.b group by 1, 2""").df()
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
