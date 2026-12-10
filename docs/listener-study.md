# Blind listening pilot

[Open the listener study](https://moul1k.github.io/MuseGraph/study/)

The pilot asks which of two excerpts sounds more like a reference melody.
One candidate track is the exact-passage retriever's top hit. The other is the
top hit from whole-track melodic cosine. The comparison tests the discovery
agent's passage retrieval strategy. It does not evaluate language planning or
playlist preference.

## Stimuli and procedure

- The pinned [Mutopia source list](../configs/listener-study-sources.json)
  records piece IDs, MIDI URLs and SHA-256 hashes. Every edition was listed as
  Public Domain by its contributor. The source pages identify the pieces and
  editions. [Mutopia license details](https://www.mutopiaproject.org/legal.html)
- The builder groups by composer and opus, falling back to the title when the
  opus is absent. It indexed 42 works. For each seed it takes eight melody notes
  near the one-third point, then retrieves across the same remaining works with
  both rankers. It takes the first 12 eligible, distinct-winner comparisons in
  a fixed hash order. The result applies to that disagreement slice.
- For both candidate tracks, choose the eight-note window with the highest exact
  melodic alignment score against the seed. This gives both rankers the same
  excerpt selection rule after they select a track. Render all three excerpts
  with the same synthesized voice, peak level and clip length of 3.5 seconds.
  The rendering normalizes tempo and uses the automatically extracted melody.
- Randomize trial order and the side shown for each algorithm independently
  for each session. The participant sees Reference, A and B. The organizer
  keeps the method key. Each trial allows A, B, no preference, or skip. The
  participant plays all three clips before rating and can replay them freely.

The public pilot uses classical repertoire with cleared source editions. The
separate POP909 study used structural labels on pop works. Listener ratings on
this pilot cannot establish preference on POP909 or Lakh.

## Collect and score ballots

Share the study URL. Participants can submit directly after the last comparison
and can download a copy. The ballot contains the choices, clip order, and random
session ID. It asks for no name or contact information. Avoid committing
participant ballots or the organizer key. If you plan to recruit
through your university or use the results as formal research, check the
study plan with the institution before recruiting.

Open the [private results dashboard](https://musegraph-listener-results.mukulkumar.chatgpt.site/)
with the organizer's ChatGPT account. It shows completed sessions, mean agent
preference, and per-comparison votes for both methods. The dashboard export
contains a JSON array of ballots. To run the local statistics on that export,
place it in the ballot directory along with any individually returned ballots.

GitHub Pages uses the `MUSEGRAPH_BALLOT_URL` repository variable to enable
submission. The public endpoint accepts ballot writes from the Pages frontend.
The organizer dashboard holds the database and blind key and authenticates reads.
Worker sources and the database migration live in `services/listener-study`.

Download the source MIDI files into `data/raw/listener-study/midi` using the
source list. Name each file `<id>.mid`. Rebuild into an ignored directory to
recover the organizer key. For the current study the output `trials.json`
should match the deployed public manifest. Keep the ballots in a separate
ignored directory and score them with the same key.

```powershell
uv run python scripts/build_listener_study.py configs/listener-study-sources.json data/raw/listener-study/midi data/processed/listener-study-render data/processed/listener-study-key.json
uv run musegraph evaluate listeners data/processed/listener-study-key.json data/processed/listener-ballots
```

The primary estimate is the mean of each completed session's proportion of
passage wins, with ties counted as half and skipped items omitted. Score sessions
with at least one rating. The CLI reports choice totals, per-trial counts, A/B
position totals and a 95% bootstrap interval resampled by session. The interval
conditions on these fixed trials. The random session ID deduplicates repeated
exports of the same ballot. Ask for one ballot per person since the site does
not authenticate listeners or deduplicate separate sessions by the same person.

No participant responses have been collected yet.
