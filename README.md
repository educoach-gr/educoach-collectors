# EduCoach collectors

Small scripts that read public Greek and EU sources about education which an AI research agent cannot read on its own: registers with no search, registers with too much noise, and listings that are empty until JavaScript runs. Each script keeps what is new and relevant and posts it to the **Inbox** of a private gateway; a daily research run reads the Inbox next to its own research. No AI here: plain requests, keyword rules, and the gateway's memory of what it has already seen.

The gateway is not part of this repository. Its address and key come from the environment (`EC_API_URL`, `EC_SECRET`); nothing secret is stored here. Without them the scripts still run with `--dry-run` and print what they would send.

They run once a day on GitHub Actions (`.github/workflows/collectors.yml`, 03:20 UTC), before the research routine.

| Collector | Source | Why a script | What it keeps |
|---|---|---|---|
| `fek.py` | ΦΕΚ (the Government Gazette), τεύχη Α and Β, through the National Printing House API (`api.et.gr/apiFEK/{issue}/{year}/{n}/{html\|pdf}`) | The API has no search: you must know the sheet number. | Walks the new numbers, reads the first pages of each PDF (`pdftotext`), splits a sheet into its acts and keeps the acts about education. About 6 of 320 Β sheets pass (two and a half weeks, November 2026). A law (τεύχος Α) is also kept when the titles of its articles are about education. |
| `diavgeia.py` | Διαύγεια open data API, for Υπουργείο Παιδείας, ΔΥΠΑ, ΙΕΠ, ΕΟΠΠΕΠ, ΕΘΑΑΕ, ΙΝΕΔΙΒΙΜ | The API works, but the Ministry alone posts ~300 acts a day, nearly all routine. | Act types Α.1.1, Α.1.2, Α.2, Α.3, Γ.3.1, 2.4.7.1, then the same topic rules. About 10 of 2,460 acts pass (ten days). All circulars (Α.3) of the Ministry are kept unless routine. |
| `browser.py` | Listing pages that are empty until JavaScript runs (`browser_sources.json`) | A plain request gets an empty shell. | Opens the page in headless Chromium, posts the links of the list (or, with `"mode": "page"`, one item when the page's text changes). |
| `trends.py` | What people in Greece follow this week, whatever it is (a game, a film, a product, a person, a statement, an event, a song): most viewed articles of the Greek Wikipedia and of any Wikipedia read from Greece (Wikimedia API), Google Trends daily searches (RSS), trending on X in Greece (getdaytrends.com), most watched games on Twitch (twitchtracker.com), Steam top sellers for Greece, the Spotify daily chart for Greece (kworb.net) | A research agent sees one day at a time; a trend shows only across days and across sources. | An article that stays in the Wikipedia top 30 for three of the last four days and was clearly lower ten days ago; an article read from Greece on two of three days; a Google search or an X trend that is still there on a second day (a single day only confirms another signal); a game whose Twitch audience doubled in a week; a new name in the Steam top ten; a song that entered the chart high. Signals about the same name are merged into one item, strongest first, at most 10 a run, each trend once a month. Not an education filter: the research decides what a trend is good for. |
| `observer.py` | The «observer» of the private repository `educoach-gr/educoach-data-pipeline` (another team's job): it reads about 1,760 university department and master's sites, 104 scholarship sources and the ministry's acts, has a model read each post into fields (deadline, amount, who can apply) and commits its exports to `data/exports/` on its main branch | Nobody can sweep that many sites every week; the job already exists and its exports are ready to read. | Open scholarships for pupils, undergraduates or master's students with 7+ days to the deadline (not PhD-only calls, not a university's discount on its own master's, never a bequest or a call tied to a place of origin, a surname or a parent's profession), events for pupils, tuition-free master's calls, the national acts it marks for a post, its judge's picks of score 3. One call found in two places is sent once, and several calls of one provider as one item. Every run, like the other collectors (a topic may have to go out the same day); the research weighs them daily against the week's number of videos and posts. |

`test_trends.py` checks the parsers and the merging of `trends.py`; `test_observer.py` the refs and the filters of `observer.py`. `relevance.py` holds what «about education» means (topics → category, routine words that drop an act). `test_filters.py` checks the rules on real titles: `python3 -m unittest collectors.test_filters`.

## What the browser collector does not do

It is a plain headless browser. It keeps Chromium's own user agent, hides nothing, and reads a page only when the site's `robots.txt` allows it. A site that answers 403/429 to automated clients has refused; those sources stay in `browser_sources.json` with `"enabled": false` and the reason in `tested`. Enable one only when the site offers a way in (a feed, an API, a changed robots.txt).

State on 19/11/2026, from a home connection (GitHub's runners have other IP addresses, so results there may differ):

- Read: Europol vacancies, Commission Blue Book traineeships (page-change watch).
- ΔΥΠΑ Νέα-Ανακοινώσεις: read from a Greek home connection, but the site does not answer GitHub's runners (timeout, 22/11/2026). Disabled; ΔΥΠΑ's decisions arrive through the Διαύγεια collector.
- Refused a headless browser: UN Careers (403), EURES (429), EMBL jobs (429).
- Refuse plain requests with 403, not tried with a browser: Cedefop (news, vacancies), OECD education, Erasmus+ news, Council of the EU traineeships, Council of Europe traineeships, Ίδρυμα Ωνάση, ΕΚΤ, ErasmusIntern.

## What the trends collector does not read

- TikTok Creative Center: answers an error to a headless browser.
- YouTube trending: sits behind a consent page.
- Netflix Top 10 and Box Office Mojo: their `robots.txt` disallows everything.
- trends24.in: its `robots.txt` asks AI tools to stay out (the X trends come from getdaytrends.com).

## Run locally

```bash
python3 -m collectors.run --dry-run --explain                 # everything, nothing sent; why each item was kept or dropped
python3 -m collectors.run --dry-run --only fek,diavgeia       # some collectors (fek, diavgeia, browser, trends)
python3 -m collectors.run --dry-run --only browser --sources dypa_news,europol_vacancies
python3 -m collectors.run --dry-run --state-file /tmp/c.json  # keep cursors between dry runs, to test «new since last run»
OBSERVER_EXPORTS=<data-pipeline>/data/exports python3 -m collectors.run --dry-run --only observer --explain
python3 -m collectors.run                                     # for real (needs the gateway config)
```

- Needs Python 3.11+, `pdftotext` (`brew install poppler` / `apt install poppler-utils`), and for the browser collector `pip install -r collectors/requirements.txt && python -m playwright install chromium` (or `CHROMIUM=<path to a Chromium binary>`).
- The observer collector reads a folder, `OBSERVER_EXPORTS` (the `data/exports` folder of a checkout of educoach-data-pipeline). On GitHub Actions the workflow makes a sparse, read-only clone of just that folder, with the secret `DATA_PIPELINE_TOKEN` (a fine-grained token limited to that repository, Contents read-only) or `DATA_PIPELINE_KEY` (a deploy key, if the organisation allows them); without either the observer collector is skipped. When the token expires the observer collector fails and the approval page shows it.
- Gateway config: `EC_API_URL` and `EC_SECRET` in the environment (GitHub secrets with the same names), else `ec.config.json` at the repo root (`{"apiUrl": …, "secret": …}`, gitignored).
- `--dry-run` prints one JSON object per post on stdout (`source`, `seed`, `error`, `cursors`, `items`); logs go to stderr.
- A first ΦΕΚ run (no cursor) finds the latest numbers by bisection and reads the last 10 Α and 40 Β sheets: about 4 minutes at ~50 requests a minute (the API allows 100).

## Gateway contract

```
POST {secret, action: "collector_state"}  →  {ok, cursors: {key: value, …}}
POST {secret, action: "inbox_add", source: "<collector>", items: [...], cursors: {...}, seed: false, error: ""}
                                          →  {ok, added, duplicates}
item = {source, title, url, published_at: "YYYY-MM-DD" | "", excerpt (≤ 600 chars), category?, ref?}
```

- The gateway dedupes on `ref` (default: `url`). Refs: `fek-<issue>-<year>-<n>`, `diavgeia-<ΑΔΑ>`, the link url, `<name>-<hash>` for a page watch, `trend-<name>-<yyyy-mm>`.
- `seed: true` records the items as seen without putting them in the Inbox (first run of a link source).
- `error` reports a failed run or failed sources; `items` may be empty.
- `category`: `school`, `admission`, `university`, `careers`, `opportunities`, `skills`, `edtech`, `policy`, `parents`, `inclusion`, `seasonal`.

Cursors: `fek_<issue>_<year>` (last number read) and `fek_<issue>_<year>_gaps` (numbers that did not exist yet, comma separated, retried); `diavgeia_<org uid>` (the day up to which POSTED acts were read; the search is by posting date, because an act issued last week can be posted today); `seeded_<name>` (a browser source has had its first run). `trends_steam_top`: the names already seen in the Steam top ten, as JSON. `trends_memory`: the Google and X terms of the last five days, as JSON. `observer_until`: the newest `first_seen` day of the observer already read (each run reads again the two days before it; the gateway drops the copies). Observer refs: `diavgeia-<ΑΔΑ>` and `fek-<issue>-<year>-<n>` for the acts (so the copy from the other collectors is dropped), else `observer-<id>` (the observer's id, also the platform's: `educoach.io/ypotrofies/<id>`).

## Add a source

- **A listing page that needs JavaScript:** add an entry to `browser_sources.json` (`name`, `label`, `url`, `category`; see `_help` in the file for `scope`, `link_regex`, `require_date`, `mode: "page"`). Test with `--dry-run --only browser --sources <name> --explain`. Its first real run only seeds.
- **A Διαύγεια body:** add its uid to `ORGS` in `diavgeia.py` (look it up in `https://diavgeia.gov.gr/opendata/organizations.json`). ΙΚΥ has no record of its own there; its scholarship acts appear under the Ministry.
- **A new kind of source:** a module with `collect(run, explain=False)` that calls `run.post(source, items, cursors)`, added to `COLLECTORS` in `run.py`. Use `common.Http` (polite gap between requests, a plain non-browser user agent) and `common.item`.
- **A topic the filters miss:** add a stem to `TOPICS` in `relevance.py` (text is matched lowercase, without accents, `ς` → `σ`), and a real title to `test_filters.py`.
