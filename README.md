# jobbot

Checks LinkedIn every 30 minutes for **new Java backend jobs (2-5 yrs, India)** and
emails you only the ones you haven't seen, newest first, so you can apply early.

Runs free on GitHub Actions. No LinkedIn login is used: it reads the public
job list (what you see in an incognito window).

```
search (5 keywords x India, last 90 min)
  -> skip already-seen ids
  -> title filter       (drops Lead / Architect / Frontend / QA / ...)
  -> open each job page (description, seniority, "first 25 applicants")
  -> JD filter          (must mention Java/Spring, needs 2-5 yrs)
  -> merge reposts + multi-city copies
  -> email + list on the Actions run page
  -> remember in data/seen_jobs.json
```

---

## Setup (about 10 minutes)

### 1. Put the code on GitHub
1. Create a new repo on GitHub, e.g. `jobbot`.
   - **Public repo = unlimited free Actions minutes.** Your secrets stay hidden;
     only the config and the seen-job ids are visible.
   - Private repo works too, but 48 runs/day uses about 1,500-2,500 of the
     2,000 free minutes/month. If you go private, change the cron to hourly.
2. Push this folder:
   ```bash
   cd jobbot
   git init && git add . && git commit -m "jobbot"
   git branch -M main
   git remote add origin https://github.com/<you>/jobbot.git
   git push -u origin main
   ```

### 2. Make a Gmail App Password
Gmail won't accept your normal password from a script.
1. Turn on 2-Step Verification for the Google account.
2. Go to <https://myaccount.google.com/apppasswords>, create one named `jobbot`.
3. Copy the 16-character password.

### 3. Add 3 secrets
Repo **Settings > Secrets and variables > Actions > New repository secret**:

| Name | Value |
|---|---|
| `SMTP_USER` | the Gmail address that sends, e.g. `you@gmail.com` |
| `SMTP_PASSWORD` | the 16-char App Password |
| `EMAIL_TO` | where to receive (can be the same address; comma-separate for several) |

Not on Gmail? Also add `SMTP_HOST` / `SMTP_PORT` to the workflow `env:` block.

### 4. Test it
**Actions** tab > **jobbot** > **Run workflow**. After a minute:
- the run page shows the matches in a table, plus counts (fetched / rejected / new),
- you get an email if anything new matched.

From then on it runs by itself at :07 and :37 every hour.
GitHub may start scheduled runs a few minutes late; the 90-minute look-back
covers that and the seen-jobs file prevents repeats.

> Tip: In Gmail, make a filter for subject `[jobbot]` -> "Never send to Spam" and
> "Mark as important", and turn on phone notifications for it.

---

## Tuning (edit `config.yaml`, commit, done)

| Want | Change |
|---|---|
| More/other searches | `search.keywords` |
| Only Bangalore + Hyderabad | `locations: [Bengaluru, Hyderabad]` |
| Skip "Senior" titles | add `senior` and `sr` to `title_exclude` |
| Strictly 2-5 yrs, drop JDs with no years | `keep_if_unknown: false` |
| Fewer requests | lower `max_pages_per_search` or drop keywords |

Every run logs why each job was skipped (`skip  Java Lead ... | title has 'lead'`),
so check the Actions log if something you expected didn't arrive.

## Run on your laptop

```bash
pip install -r requirements.txt
python -m jobbot --dry-run          # print matches, no email, no state saved
python -m jobbot --dry-run --since-minutes 1440   # judge the filters on the last 24h
python -m pytest -q                 # tests
```
To email from your laptop, export `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_TO` first.
You can schedule it with `cron` (Linux/macOS) or Task Scheduler (Windows) instead
of GitHub, which also helps if LinkedIn starts rate-limiting GitHub's servers.

---

## Adding more sites later (Naukri, Greenhouse, Lever, ...)

Each site is one file in `jobbot/sources/`. Everything else (dedupe, filters,
email) is shared.

1. Create `jobbot/sources/greenhouse.py`:
   ```python
   from jobbot.models import Job
   from jobbot.sources.base import Source

   class GreenhouseSource(Source):
       name = "greenhouse"

       def search(self) -> list[Job]:
           jobs = []
           for company in self.cfg.get("companies", []):
               url = f"https://boards-api.greenhouse.io/v1/boards/{company}/jobs?content=true"
               for p in self.session.get(url, timeout=20).json().get("jobs", []):
                   jobs.append(Job(
                       source="greenhouse", source_id=str(p["id"]),
                       title=p["title"], company=company,
                       location=(p.get("location") or {}).get("name", ""),
                       url=p["absolute_url"], description=p.get("content", ""),
                       posted_date=p.get("updated_at", "")[:10],
                   ))
           return jobs
   ```
2. Register it in `jobbot/sources/__init__.py`:
   `SOURCES = {"linkedin": LinkedInSource, "greenhouse": GreenhouseSource}`
3. Enable it in `config.yaml`:
   ```yaml
   sources:
     greenhouse:
       enabled: true
       companies: [razorpay, stripe]
   ```

Greenhouse and Lever have official public JSON APIs, so they're the easiest
and most reliable to add. Naukri has no public API, so it would need page parsing
like the LinkedIn source.

---

## Good to know
- The public LinkedIn list is a **subset** of what you see logged in. Treat this
  as an early-alert feed, not a full inventory.
- LinkedIn changes its page markup sometimes. If every search logs `0 cards`,
  the selectors in `jobbot/sources/linkedin.py` need updating.
- Automated access is against LinkedIn's User Agreement. This bot keeps it light
  (a few dozen requests every 30 min, with pauses) and never uses your account.
  Don't add your LinkedIn cookies to it.
