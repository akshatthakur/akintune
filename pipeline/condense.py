"""Download a random sample of slices and reduce each to per-listener counts.

Each slice holds the full history of a few hundred listeners. We keep one row
per listener and recording: plays before the cutoff, plays after it, and when
it was first and last played. The raw slice is deleted straight away.

Usage: python condense.py [number of slices] [parallel downloads]
"""
import json, random, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import duckdb
from slices import URL

DATA = Path(__file__).parent.parent / "data"
CUTOFF = "2026-01-01"


def run(s):
    out = DATA / "plays" / s["name"]
    if out.exists():
        return
    raw = DATA / f"raw-{s['name']}"
    subprocess.run(["curl", "-sf", "--retry", "8", "--retry-delay", "5", "--retry-all-errors", "-r",
                    f"{s['start']}-{s['start'] + s['size'] - 1}", "-o", raw, URL], check=True)
    assert raw.stat().st_size == s["size"]
    con = duckdb.connect()
    con.sql("set threads=1; set memory_limit='1500MB'")
    tmp = out.with_suffix(".tmp")
    con.sql(f"""copy (
        select user_id, recording_mbid::uuid as recording, any_value(artist_credit_id) as credit,
               mode(release_mbid)::uuid as release,
               (count(*) filter (listened_at < '{CUTOFF}'))::int as before,
               (count(*) filter (listened_at >= '{CUTOFF}'))::int as after,
               min(listened_at)::date as first, max(listened_at)::date as last
        from '{raw}' where recording_mbid is not null and listened_at >= '2005-01-01'
        group by 1, 2) to '{tmp}' (format parquet, compression zstd)""")
    raw.unlink()
    tmp.rename(out)
    print("done", s["name"], flush=True)


if __name__ == "__main__":
    n, workers = int(sys.argv[1]), int(sys.argv[2])
    (DATA / "plays").mkdir(exist_ok=True)
    slices = json.loads((DATA / "slices.json").read_text())
    random.Random(7).shuffle(slices)
    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(run, slices[:n]))
