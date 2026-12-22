# Akin Tune

name a few artists, albums or songs you love, and it finds you more, from the well known to the
ones almost nobody has heard.

recommenders struggle in two places: when they've only just met you, and when the music is too
new or too obscure for many people to have played it. I built this to work on both.

it can also find a path between any two artists, one short step at a time. Miles Davis to Slayer
takes 15 artists.

everything runs in your browser and your picks never leave it. the clips come from Apple Music,
which only hears about the one you play.

## using it

1. choose whether to go by artists, albums or songs.
2. type one in and pick it from the list. for albums and songs you can type the title, the
   artist or both. do that a few more times, up to 10.
3. hit *play* to hear a clip. if it suggests something you already love, hit *+ add* and it joins
   your picks. *not this* takes it away, along with some of what's like it.
4. drag *how far out?* toward *obscure* to hear lesser-known music.
5. hit *copy link* to send your list to someone.

**in common** goes back to the people who play all of your picks, and shows what comes up with
them more than with everyone else. if there are too few of them, it isn't shown and you get side A
on its own.

**side A** is what people with your taste keep playing. **side B** has too few listeners
to learn much from, so I go off what's known about the music: genre, era, and who made it or
worked on it. expect side B to miss more often.

for **path**, pick where to start and where to end. the slider goes from a shortcut to the scenic
way, and *not this* goes around someone.

if you go by albums or songs, you won't get anything back by an artist you picked, and each
artist only shows up once per side.

each pick cuts a groove into the record, and its shape comes from that pick's own numbers. hover
over a pick to find its groove. the tonearm does the same thing as the slider, and you can drag
it.

there are a few things hidden on the record too. it's worth touching.

the pink bits tell you which of your picks brought something here, and by how much.

## how it works

- **side A.** I took who listens to what from ListenBrainz and squeezed it down to 128 numbers
  per artist (a truncated SVD). artists with similar crowds end up with similar numbers. your
  taste is just your picks added together. albums and songs each get their own model, built the
  same way.
- **in common.** adding picks together blurs them when they have little in common. Miles Davis,
  Slayer and Taylor Swift average out to classic rock. so this one skips the numbers and counts
  people instead. it needs at least 25 who play every pick, and it marks down whatever everyone
  plays anyway.
- **path.** about 8,800 artists, each linked to the 20 closest to them, and a shortest path
  search (Dijkstra) between the two you pick. the slider sets how much a big jump costs. artists
  known mostly for guest spots are left out, because they made for strange detours.
- **not this.** it gets subtracted from your taste, at half the strength of a pick.
- **side B.** no listeners means no numbers, so a ridge regression guesses them from what
  MusicBrainz knows about them. for albums and songs, that includes the artist's other work.
- **what counts as one thing.** you've heard an album if you've played three of its tracks.
  versions of a song with the same artist and title, like the single and the remaster, count as
  one song.
- **the slider.** it sets how hard famous picks get marked down.
- **the browser part.** the numbers are stored at 8 bits each, about 10 MB for each of the
  three, plus 2 to 6 MB for who plays what. each one only loads when you open it. tests check
  that the JavaScript gives the same answers as the Python.

## how well it does

### artists

I hid 1,078 listeners from the model, showed it a few of each person's favourites, and
asked it to find the rest of their top 100. higher is better, and 1 is perfect (NDCG@20).

| | 1 pick | 3 picks | 5 picks | 10 picks |
| --- | --- | --- | --- | --- |
| **Akin Tune** | **0.303** | **0.417** | **0.456** | 0.487 |
| people who like X also like Y | 0.301 | **0.417** | 0.443 | 0.460 |
| matrix factorization (iALS) | 0.281 | 0.378 | 0.433 | **0.493** |
| just the most popular artists | 0.179 | 0.179 | 0.179 | 0.179 |
| matching genre tags | 0.049 | 0.076 | 0.092 | 0.111 |

it's level with "people who like X also like Y" at one and three picks and ahead after that.
matrix factorization is slightly better at ten. I kept this one because it does better with
fewer picks, and that's what this is for.

for new music, I trained it on plays up to the end of 2025 and asked it about artists who
debuted in 2026.

| | Akin Tune | matching genre tags | random |
| --- | --- | --- | --- |
| debuts MusicBrainz knows something about (1,535) | 0.120 | 0.057 | 0.005 |
| every debut (5,241) | 0.072 | 0.034 | 0.002 |

that's about twice as good as matching tags.

for the "in common" list, I counted how many of its 8 artists were in the rest of a listener's
top 100. it goes for lesser-known music, which is harder to get right, so it only makes sense next
to side A turned about as far toward obscure.

| | 2 picks | 3 picks | 4 picks |
| --- | --- | --- | --- |
| in common | 41% | 44% | 44% |
| side A, about as obscure | 35 to 43% | 34 to 47% | 41 to 54% |
| side A, where the slider starts | 52% | 62% | 67% |

so it's about as good as side A at the same depth, not better. I added it because it finds
different things, and it can tell you how many people they came from. it had enough people to go
on for 54% of listeners with two picks, and 17% with four.

### albums

the same test, with 834 listeners. here a list can't include artists you picked and each artist
only appears once, so don't compare these scores with the ones for artists.

| | 1 pick | 3 picks | 5 picks | 10 picks |
| --- | --- | --- | --- | --- |
| **Akin Tune** | **0.192** | **0.263** | **0.293** | **0.308** |
| people who like X also like Y | 0.155 | 0.240 | 0.274 | 0.283 |
| matrix factorization (iALS) | 0.184 | 0.244 | 0.278 | 0.301 |
| the artist model, plus each artist's best known album | 0.167 | 0.226 | 0.232 | 0.230 |
| just the most popular albums | 0.104 | 0.102 | 0.099 | 0.092 |

ahead of everything else I tried, however many picks you give it. for 11,381 albums released
in 2026, it scored 0.126, against 0.051 for matching tags.

### songs

980 listeners, same rules.

| | 1 pick | 3 picks | 5 picks | 10 picks |
| --- | --- | --- | --- | --- |
| **Akin Tune** | **0.102** | **0.140** | **0.150** | **0.151** |
| people who like X also like Y | 0.079 | 0.128 | 0.142 | 0.146 |
| matrix factorization (iALS) | 0.100 | 0.132 | 0.144 | 0.147 |
| the artist model, plus each artist's best known song | 0.086 | 0.100 | 0.097 | 0.088 |
| just the most popular songs | 0.041 | 0.039 | 0.037 | 0.034 |

songs are the hardest of the three. it's level with matrix factorization at one pick and
slightly ahead from three. against "people who like X also like Y", it's ahead up to five picks
and about level at ten.

the full numbers, with 95% intervals, are in [`results.json`](results.json).

## things I changed my mind about

- **matrix factorization.** this was the original plan, but a simpler model did better with
  three picks, so I switched.
- **fine-tuning.** I trained the model directly on guessing favourites from a few picks. it
  drifted toward famous artists and got worse at three and ten picks, so I left it out.
- **letting everyone count the same.** seven people with about ten albums each, mostly the same
  chillout records, had bent the first album model enough to put piano music next to Portishead.
  very small libraries count for less now, and all three models got better for it. I found this
  after the first test run, chose the fix on separate listeners, then ran the test again.
- **mixing those people into side A.** it moved the artist scores by less than 2% and did nothing for
  albums, so side A stays as it was and they get a list of their own.
- **more numbers per artist.** 256 was about 1% better than 128, for twice the download, so
  I stayed with 128.

## the fine print

- people on ListenBrainz chose to log what they play, so they don't represent everyone who
  listens to music.
- I used 52 of the 256 pieces of the December 2026 data, which is 23,907 listeners. only 11,654
  had enough history before 2026 to test with.
- only 29% of the 2026 debuts had any tags or collaborators listed. some of those were probably
  added after people started listening, which may flatter the score.
- the browser gets a list of who plays what, so it can count people. there are no names or play
  counts in it, the listeners are shuffled, and anything with fewer than 50 listeners is left out.
  the full data is already public on ListenBrainz.
- if it suggests something you'd love but haven't played yet, the test counts that as wrong.
- MusicBrainz has no release date I could use for songs, so I only tested new music on artists
  and albums.
- "people who like X also like Y" got less tuning than the others, so it might have a little
  more in it.

## code

```
pipeline/
  slices.py       finds the pieces of the ListenBrainz dump
  condense.py     downloads them and keeps only the play counts
  metadata.sh     artist facts from MusicBrainz
  prepare.py      turns plays into listeners and artists, and splits off the test group
  model.py        the model
  facts.py        tags, country, era and collaborators
  baselines.py    the simpler things it has to beat
  evaluate.py     the tests for artists
  export.py       trains on everyone and writes the files for the browser
  crowd.py        the people who play all of your picks
  evaluate_crowd.py, export_crowd.py
                  the test for that, and the files it needs in the browser
  works.py, works_eval.py, evaluate_works.py, export_works.py
                  the same steps for albums and songs
  experiments/    ideas I tried and left out
web/src/          the web app. engine.js does the recommending, record.js the record,
                  sound.js the sounds, people.js and routes.js the rest, clips.js the clips
web/test/         checks that the browser and Python agree
```

## credits

- listening data is from [ListenBrainz](https://listenbrainz.org/data/) (CC0).
- artist facts are from [MusicBrainz](https://musicbrainz.org/). the tags are under
  [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/), and so is everything
  in `web/public/model`, since it's partly built from them.
