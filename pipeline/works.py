"""Build the album and song versions of the listener x item data.

Albums: MusicBrainz release groups (albums and EPs, without compilations, DJ mixes
or spoken word). Someone has heard an album once they have played 3 of its tracks.

Songs: recordings with the same artist and title are merged, so the album version,
the single and the remaster count as one song.

Listeners keep the split they were given in prepare.py.
"""
import duckdb
from prepare import DATA, MB

MIN_LISTENERS = {"album": 10, "song": 15}
MAX_ITEMS = {"album": 500, "song": 1000}


def main():
    con = duckdb.connect(str(DATA / "work.duckdb"))
    con.sql(f"set memory_limit='4500MB'; set threads=2; set preserve_insertion_order=false; set temp_directory='{DATA}/tmp'")

    def table(name, cols):
        n = len(open(MB / name, encoding="utf8").readline().split("\t"))
        types = "{" + ",".join(f"'c{i}':'VARCHAR'" for i in range(n)) + "}"
        con.sql(f"""create or replace table {name} as select {','.join(f'{e} as {a}' for a, e in cols.items())}
            from read_csv('{MB / name}', delim='\t', quote='', escape='', header=false, nullstr='\\N',
            columns={types}, auto_detect=false, max_line_size=10000000)""")

    table("release", dict(gid="c1::uuid", rg="c4::int"))
    table("release_group_secondary_type_join", dict(rg="c0::int", type="c1::int"))
    table("release_group_tag", dict(rg="c0::int", tag="c1::int", votes="c2::int"))

    plays = f"read_parquet('{DATA}/plays/*.parquet')"
    con.sql(f"""create or replace table names as
        select recording_mbid::uuid as rec, any_value(combined_lookup) as key, any_value(recording_name) as name
        from read_csv('{DATA}/canonical/canonical_musicbrainz_data.csv', header=true, all_varchar=true, max_line_size=10000000)
        where recording_mbid::uuid in (select distinct recording from {plays}) group by 1""")

    con.sql(f"""create or replace table album_all as
        select user_id as u, r.rg as raw, sum(before)::int as before, sum(after)::int as after,
            count(*) filter (before > 0) as tracks_before, count(*) filter (after > 0) as tracks_after
        from {plays} p join release r on r.gid = p.release join release_group g on g.id = r.rg
        where g.type in (1, 3) and g.credit <> 1
          and g.id not in (select rg from release_group_secondary_type_join where type in (1, 3, 4, 5, 8, 11))
        group by 1, 2 having count(*) >= 3""")
    con.sql("""create or replace table album_ids as select raw, (row_number() over (order by raw))::int as a,
        g.credit, g.gid, g.name from (select distinct raw from album_all) join release_group g on g.id = raw""")

    con.sql(f"""create or replace table song_ids as
        select key, (row_number() over (order by key))::int as a, arg_max(recording, n) as gid, arg_max(credit, n) as credit,
            arg_max(name, n) as name
        from (select key, recording, any_value(credit) as credit, any_value(name) as name, count(*) as n from {plays} p join names on rec = recording
              group by 1, 2) group by key having sum(n) >= 3""")
    con.sql(f"""create or replace table song_all as
        select user_id as u, s.a as raw, sum(before)::int as before, sum(after)::int as after
        from {plays} p join names on rec = recording join song_ids s using (key) group by 1, 2""")

    for kind in ("album", "song"):
        heard = "tracks_before >= 3" if kind == "album" else "before > 0"
        since = "tracks_after >= 3" if kind == "album" else "after > 0"
        key = "join album_ids i using (raw)" if kind == "album" else "join song_ids i on i.a = t.raw"
        con.sql(f"""create or replace table {kind}_ua as select u, i.a, before, after, {heard} as heard, {since} as since
            from {kind}_all t {key}""")
        con.sql(f"""create or replace table {kind}_pre as select u, a, before as n from {kind}_ua join listeners using (u)
            where heard qualify row_number() over (partition by u order by before desc, a) <= {MAX_ITEMS[kind]}""")
        con.sql(f"""create or replace table {kind}_items as select a, count(*)::int as listeners from {kind}_pre
            join listeners using (u) where split = 'train' group by a having count(*) >= {MIN_LISTENERS[kind]}""")
        con.sql(f"drop table {kind}_all")
        print(kind, con.sql(f"select count(*), (select count(*) from {kind}_pre), (select max(listeners) from {kind}_items) from {kind}_items").fetchall())
    con.sql("drop table names")


if __name__ == "__main__":
    main()
