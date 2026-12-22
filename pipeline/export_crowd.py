"""Write the listener data and the map of routes the browser uses. Run after export.py and export_works.py.

people.bin: for each item with enough listeners, who plays it, as gaps between listener numbers. The
numbers are shuffled and mean nothing, there are no play counts, and rarely played items are left out.
routes.bin: artists worth passing through, and the 20 closest to each of them.
"""
import json, uuid
import pandas as pd
from common import *
from crowd import *
from export_works import MOST

WEB = Path(__file__).parent.parent / "web"
CLOSE, STOP = 20, 100
LISTENERS = {
    "artists": ("artist", "select u, a, coalesce(before, 0) + coalesce(after, 0) as n from ua", 500),
    "albums": ("album_ids", "select u, a, before + after as n from album_ua where heard or since", MOST["album"]),
    "songs": ("song_ids", "select u, a, before + after as n from song_ua", MOST["song"]),
}


def varint(gaps):
    out = bytearray()
    for g in gaps:
        while g > 127:
            out.append(g & 127 | 128); g >>= 7
        out.append(g)
    return out


def matrix(con, kind, catalog, gids):
    table, plays, most = LISTENERS[kind]
    key = "id" if kind == "artists" else "a"
    con.register("cat", pd.DataFrame({"gid": gids, "c": np.arange(len(gids))}))
    d = con.sql(f"""with everyone as (select * from ({plays}) qualify count(*) over (partition by u) >= 10
        and row_number() over (partition by u order by n desc, a) <= {most})
        select dense_rank() over (order by u) - 1 as r, c from everyone join {table} t on t.{key} = everyone.a
        join cat on cat.gid = t.gid::varchar""").fetchnumpy()
    r, c = np.asarray(d["r"]), np.asarray(d["c"])
    r = np.random.default_rng(int.from_bytes(__import__("os").urandom(8), "big")).permutation(r.max() + 1)[r]
    X = sp.csr_matrix((np.ones(len(r), np.float32), (r, c)), (r.max() + 1, len(gids)))
    n = np.asarray(X.sum(0)).ravel()
    assert (n == np.array(catalog["heard"][:len(gids)])).all(), "the catalog was made from different data"
    return X, n


if __name__ == "__main__":
    con = connect()
    for kind in LISTENERS:
        folder = WEB / "public" / "model" / kind
        catalog = json.loads((folder / "catalog.json").read_text()); L = catalog["learned"]
        gids = [str(uuid.UUID(bytes=bytes(x))) for x in np.fromfile(folder / "ids.bin", np.uint8).reshape(-1, 16)[:L]]
        X, n = matrix(con, kind, catalog, gids); crowd = Crowd(X, n)
        out = bytearray(np.array([X.shape[0], crowd.m], np.uint32).tobytes())
        for i in range(crowd.m):
            who = np.sort(crowd.B.indices[crowd.B.indptr[i]:crowd.B.indptr[i + 1]])
            out += varint(np.diff(who, prepend=0).tolist())
        (folder / "people.bin").write_bytes(out)
        print(kind, X.shape, "items", crowd.m, "pairs", int(crowd.B.nnz), "MB", round(len(out) / 1e6, 1), flush=True)

        # So the JavaScript can be tested against these numbers.
        rng = np.random.default_rng(4); fixture = []
        while len(fixture) < 4:
            p = np.sort(rng.choice(300, len(fixture) % 3 + 2, replace=False)); z, both, people = crowd.common(p)
            if people < ENOUGH:
                continue
            top = np.argsort(-z, kind="stable")[:8]
            fixture.append({"picks": p.tolist(), "people": people, "top": top.tolist(), "score": z[top].round(5).tolist(), "both": both[top].astype(int).tolist()})
        (WEB / "test" / f"{kind}-people.json").write_text(json.dumps(fixture))

        if kind == "artists":
            # Someone known mostly from other people's songs makes a strange stop, so they're left out.
            con.register("cat", pd.DataFrame({"gid": gids, "i": np.arange(L)}))
            lead = con.sql(f"""select i, coalesce(sum(before + after) filter (pos = 0), 0) / sum(before + after) as own
                from '{DATA}/plays/*.parquet' p join artist_credit_name c using (credit) join artist t on t.id = c.artist
                join cat using (gid) group by i order by i""").df()
            own = np.zeros(L); own[lead.i] = lead.own
            stops = np.flatnonzero((n >= STOP) & (own >= .5))
            V = np.fromfile(folder / "vectors.bin", np.int8).reshape(-1, catalog["dim"])[stops].astype(np.float32)
            V /= np.linalg.norm(V, axis=1, keepdims=True); S = V @ V.T; np.fill_diagonal(S, -1)
            close = np.argpartition(-S, CLOSE, axis=1)[:, :CLOSE]
            np.concatenate([[len(stops), CLOSE], stops, close.ravel()]).astype(np.uint16).tofile(folder / "routes.bin")
            print("stops", len(stops))
