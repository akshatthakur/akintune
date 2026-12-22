# Akin Tune

name a few artists you love, and it finds you more, from the well known to the ones almost
nobody has heard.

recommenders struggle in two places: when they've only just met you, and when the music is too
new or too obscure for many people to have played it. I built this to work on both.

everything runs in your browser and your picks never leave it. currently free to use since I
have a day job.

## using it

1. type in an artist you love and pick them from the list. do that a few more times, up to 10.
2. drag *how far out?* toward *obscure* to hear lesser-known artists.
3. hit *copy link* to send your list to someone.

**side A** is what people with your taste keep playing. **side B** is artists with too few
listeners to learn anything from, so they're placed by genre, country, era and who they've
worked with. expect side B to miss more often.

the bolder a name is, the more people have heard it. the pink bits tell you which of your
picks brought it here, and by how much.

## how it works

- **side A.** I took who listens to whom from ListenBrainz and squeezed it down to 128 numbers
  per artist (a truncated SVD). artists with similar crowds end up with
  similar numbers. your taste is just your picks added together.
- **side B.** no listeners means no numbers, so a ridge regression guesses them from what
  MusicBrainz knows about the artist.
- **the slider.** it sets how hard famous artists get marked down.
- **the browser part.** the numbers are stored at 8 bits each, which comes to about 10 MB. a
  test checks that the JavaScript gives the same answers as the Python.

## how well it does

I hid 1,078 listeners from the model, showed it a few of each person's favourites, and
asked it to find the rest of their top 100. higher is better, and 1 is perfect (NDCG@20).

| | 1 pick | 3 picks | 5 picks | 10 picks |
| --- | --- | --- | --- | --- |
| **Akin Tune** | **0.309** | 0.412 | **0.450** | 0.479 |
| people who like X also like Y | 0.301 | **0.417** | 0.443 | 0.460 |
| matrix factorization (iALS) | 0.281 | 0.378 | 0.433 | **0.493** |
| just the most popular artists | 0.179 | 0.179 | 0.179 | 0.179 |
| matching genre tags | 0.049 | 0.076 | 0.092 | 0.111 |

so it's slightly ahead with one pick, tied at three, and beaten by matrix factorization at ten.
I kept it because it does better with fewer picks, and that's what this is for.

for new music, I trained it on plays up to the end of 2025 and asked it about artists who
debuted in 2026.

| | Akin Tune | matching genre tags | random |
| --- | --- | --- | --- |
| debuts MusicBrainz knows something about (1,535) | 0.114 | 0.057 | 0.005 |
| every debut (5,241) | 0.069 | 0.034 | 0.002 |

that's about twice as good as matching tags. the full numbers, with 95% intervals, are in [`results.json`](results.json).

## things I changed my mind about

- **matrix factorization.** this was the original plan, but a simpler model did better with
  three picks, so I switched.
- **fine-tuning.** I trained the model directly on guessing favourites from a few picks. it
  drifted toward famous artists and got worse at three and ten picks, so I left it out.
- **more numbers per artist.** 256 was about 1% better than 128, for twice the download, so
  I stayed with 128.

## the fine print

- people on ListenBrainz chose to log what they play, so they don't represent everyone who
  listens to music.
- I used 52 of the 256 pieces of the December 2026 data, which is 23,907 listeners. only 11,654
  had enough history before 2026 to test with.
- only 29% of the 2026 debuts had any tags or collaborators listed. some of those were probably
  added after people started listening, which may flatter the score.
- if it suggests something you'd love but haven't played yet, the test counts that as wrong.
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
  evaluate.py     the tests above
  export.py       trains on everyone and writes the files for the browser
  experiments/    ideas I tried and left out
web/src/          the web app. engine.js does the recommending
web/test/         checks that the browser and Python agree
```

## credits

- listening data is from [ListenBrainz](https://listenbrainz.org/data/) (CC0).
- artist facts are from [MusicBrainz](https://musicbrainz.org/). the tags are under
  [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/), and so is everything
  in `web/public/model`, since it's partly built from them.
