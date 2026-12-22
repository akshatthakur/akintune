#!/bin/sh
# Fetch only the MusicBrainz tables we use, streaming so the archives never touch the disk.
set -e
mkdir -p "$(dirname "$0")/../data/mb"
cd "$(dirname "$0")/../data/mb"
BASE=https://data.metabrainz.org/pub/musicbrainz/data/fullexport
DUMP=${1:-$(curl -s $BASE/LATEST)}
curl -sf "$BASE/$DUMP/mbdump-derived.tar.bz2" | tar xj mbdump/artist_tag mbdump/tag mbdump/release_group_meta mbdump/release_group_tag
curl -sf "$BASE/$DUMP/mbdump.tar.bz2" | tar xj mbdump/artist mbdump/artist_credit_name mbdump/area mbdump/release mbdump/release_group mbdump/release_group_secondary_type_join mbdump/l_artist_artist mbdump/link mbdump/genre
echo "$DUMP" > DUMP
