"""List the byte offset of every Parquet slice in the ListenBrainz Spark dump.

The dump is an uncompressed tar, so slices can be fetched one at a time with
HTTP range requests instead of downloading the whole archive.
"""
import json, urllib.request
from pathlib import Path

DUMP = "listenbrainz-dump-2852-20261215-000003-full"
URL = (f"https://data.metabrainz.org/pub/musicbrainz/listenbrainz/fullexport/{DUMP}/"
       f"{DUMP.replace('dump-', 'spark-dump-')}.tar")
OUT = Path(__file__).parent.parent / "data" / "slices.json"


def read(start, length):
    req = urllib.request.Request(URL, headers={"Range": f"bytes={start}-{start + length - 1}"})
    return urllib.request.urlopen(req, timeout=60).read()


def main():
    offset, slices = 0, []
    while True:
        head = read(offset, 2048)
        block = 0
        if len(head) < 512 or head[0] == 0:
            break
        if chr(head[156]) == "x":  # pax record, always one 512-byte block here
            block = 1024
        h = head[block:block + 512]
        name = h[:100].split(b"\0")[0].decode()
        raw = h[124:136]
        size = int.from_bytes(raw[1:], "big") if raw[0] & 0x80 else int(raw.strip(b"\0 "), 8)
        start = offset + block + 512
        if name.endswith(".parquet"):
            slices.append({"name": name.rsplit("/", 1)[-1], "start": start, "size": size})
        offset = start + (size + 511) // 512 * 512
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(slices))
    print(len(slices), "slices,", round(sum(s["size"] for s in slices) / 1e9, 1), "GB")


if __name__ == "__main__":
    main()
