# Nyheter

A news page with two tabs:

- **Nyheter**: articles from RSS feeds, with image, title and ingress, newest first. Clicking
  an article opens it on the publisher's site.
- **Sport i dag**: sport on Norwegian TV and streaming services, from
  [tvkampen.com](https://www.tvkampen.com), one day at a time.

The news uses the same feeds as the termkit `newsboat-newspaper.py` script (VG, NRK, E24, TV 2,
Hacker News), but fetches them directly, so newsboat is not required.

## Run locally

Python 3.9+ and nothing else (standard library only):

```bash
python3 server.py
```

Opens <http://localhost:8765/> in your browser. Options:

| Flag | Description |
|---|---|
| `--port N` | Serve on another port (default 8765) |
| `--no-browser` | Don't open the page on start |

## Feeds

Edit `feeds.txt`, one RSS URL per line (`#` starts a comment).

An optional second column sets a fallback image for items that have none, a file in `public/`:

```
https://news.ycombinator.com/rss  hn.svg
```

## Sport i dag

Open the tab, or go straight to `#sport`. A sport day runs from 06:00 to 06:00 the next day,
Oslo time, so tonight's late games belong to today.

- **Day picker**: from 3 days back to 10 days ahead, with arrows for the previous and next day.
- **Vis tidligere**: today starts at what is live or upcoming; the button adds what has
  already finished since 06:00. An event counts as finished when tvkampen says so, or three
  hours after it starts (until then it is marked LIVE).
- **Buttons**:

  | Button | Shows |
  |---|---|
  | Høydepunkter (default) | Events on Viaplay (including the V sport channels), TV 2, NRK, HBO Max or VG |
  | Alle | Every event |
  | TV | Events on a linear TV channel (V sport, TV 2 Sport, Eurosport, SVT …), not only streaming |
  | Vintersport, Fotball | Events in that sport |
  | TV 2, Viaplay, NRK, HBO, VG | Events on that provider; its channels are marked |

The address keeps what you picked, e.g. `#sport/fotball/2026-11-28`, so a view can be
bookmarked or shared. The scores and status are as of the day's fetch (see below), so they do
not update during the day.

## Hosting on Vercel

The repo deploys to Vercel as is, on the free Hobby plan:

1. On <https://vercel.com>, sign in with GitHub and choose **Add New → Project**.
2. Import `hbleie/nyheter` and press **Deploy**. Leave the settings as they are; `vercel.json`
   sets them.

Every push to `main` deploys again. The feeds and the sport are fetched when someone opens the
page, so there is no schedule to maintain.

## How it works

- `feeds.py` fetches every feed in parallel, merges the items, removes duplicates by URL and
  sorts by publish time. Images come from `<enclosure>`, `media:content`, `media:thumbnail`,
  VG's `vg:img`, or the first `<img>` in the description. Results are reused for 60 seconds.
- `/articles.json` returns the articles. Locally `server.py` serves it; on Vercel it is the
  Python function `api/articles.py`, and Vercel's CDN caches it for 60 seconds, so a refresh
  shows news at most a minute old.
- `public/index.html` is the page. It loads `articles.json`, filters by source and renders
  30 articles at a time as you scroll, and checks for new stories every minute (shown as a
  "nye saker" button rather than reshuffling the page under you).
- `sport.py` fetches one sport day from tvkampen's
  `api/fixtures/bydate?day=…&dayBreakHour=6&tz=Europe/Oslo` and trims each event to what the
  page needs. Each channel carries a `tv` flag (tvkampen's `is_streaming: false`), and each
  event a `highlight` flag for the Høydepunkter providers.
- `/sport.json?day=YYYY-MM-DD` returns one day (today if left out; days outside 3 back to
  10 ahead give 400). Locally `server.py` serves it; on Vercel it is `api/sport.py`. Each day
  is fetched once and kept until the next 06:00, in memory and on Vercel's CDN, so tvkampen is
  asked at most once a day per date. A failed fetch is retried after 5 minutes.
- The page filters the day's events in the browser and re-renders every minute to move the
  LIVE badges along.
