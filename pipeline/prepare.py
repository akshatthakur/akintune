"""Turn per-listener recording counts into listener x artist matrices and artist features."""
import duckdb, numpy as np
from pathlib import Path

DATA = Path(__file__).parent.parent / "data"
MB = DATA / "mb" / "mbdump"
MIN_LISTENERS = 10     # an artist needs this many training listeners to be learned directly
MAX_ARTISTS = 500      # keep each listener's most played artists, so heavy users don't dominate


def main():
    con = duckdb.connect(str(DATA / "work.duckdb"))
    con.sql("set memory_limit='4GB'; set threads=2")

    def table(name, cols):
        """MusicBrainz tables are headerless Postgres COPY files; load the columns we name by position."""
        n = len(open(MB / name, encoding="utf8").readline().split("\t"))
        types = "{" + ",".join(f"'c{i}':'VARCHAR'" for i in range(n)) + "}"
        pick = ",".join(f"{expr} as {alias}" for alias, expr in cols.items())
        con.sql(f"""create or replace table {name} as select {pick} from read_csv('{MB / name}', delim='\t',
                 quote='', escape='', header=false, nullstr='\\N', columns={types}, auto_detect=false,
                 max_line_size=10000000)""")

    table("artist", dict(id="c0::int", gid="c1", name="c2", sort="c3", born="try_cast(c4 as int)", type="c10::int",
                         area="c11::int", note="c13"))
    table("artist_credit_name", dict(credit="c0::int", pos="c1::int", artist="c2::int", name="c3", joiner="c4"))
    table("area", dict(id="c0::int", name="c2", type="c3::int"))
    table("tag", dict(id="c0::int", name="c1"))
    table("artist_tag", dict(artist="c0::int", tag="c1::int", votes="c2::int"))
    table("l_artist_artist", dict(link="c1::int", a="c2::int", b="c3::int"))
    table("genre", dict(name="c2"))
    table("release_group", dict(id="c0::int", gid="c1", name="c2", credit="c3::int", type="c4::int"))
    table("release_group_meta", dict(id="c0::int", year="try_cast(c2 as int)"))

    # Plays per listener and artist. Every artist on a joint credit gets the play.
    con.sql(f"""create or replace table ua as
        select user_id as u, n.artist as a, sum(before)::int as before, sum(after)::int as after
        from '{DATA}/plays/*.parquet' p join artist_credit_name n on n.credit = p.credit
        join artist t on t.id = n.artist where coalesce(t.note, '') not ilike '%special purpose artist%' and t.id > 2 group by 1, 2""")
    # First release year of anything credited to the artist.
    con.sql("""create or replace table debut as select n.artist as a, min(m.year) as year
        from release_group g join release_group_meta m using (id)
        join artist_credit_name n on n.credit = g.credit where m.year is not null group by 1""")
    # Listeners with at least 10 artists before the cutoff, split 80/10/10 by a hash of their id.
    con.sql(f"""create or replace table listeners as
        select u, case when hash(u + 11) % 10 = 0 then 'test' when hash(u + 11) % 10 = 1 then 'valid'
               else 'train' end as split
        from ua where before > 0 group by u having count(*) >= 10""")
    con.sql(f"""create or replace table pre as select u, a, before as n from ua join listeners using (u)
        where before > 0 qualify row_number() over (partition by u order by before desc, a) <= {MAX_ARTISTS}""")
    con.sql(f"""create or replace table items as select a, count(*)::int as listeners from pre join listeners using (u)
        where split = 'train' group by a having count(*) >= {MIN_LISTENERS}""")
    con.sql("select split, count(*) as listeners from listeners group by 1").show()
    con.sql("select count(*) as learned_artists from items").show()
    con.sql("select count(*) as pairs from pre").show()


if __name__ == "__main__":
    main()
