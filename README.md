# Wafflers Studios portfolio site

`public/` is the whole website. `update.py` keeps `public/videos.json` in step with the YouTube
channel, and `.github/workflows/site.yml` runs it every 30 minutes on GitHub and republishes.

**Preview:** `python -m http.server 8790 -d public`, then open http://localhost:8790

**Sorting** is automatic, from the YouTube title and description (rules in `update.py`):
"forking" → Forking News · commentary words or hashtags → Commentary · any long-form, or a Short
that says "full video" → Stories · a Short with no description, or `#meme` → Memes · other Shorts → Takes.

**Fix one video** in `overrides.json`, by YouTube ID. You can set `strand` (`commentator`, `stories`,
`news`, `takes`, `memes`), `sport`, `title`, `blurb`, `published`, `thumb` (a file in `public/covers/`),
or `"hide": true`. These change the site only, never YouTube.
Deleted and private videos drop off by themselves. **Unlisted ones don't**: hide those here.

**Link straight to one video** by adding its ID: `/#ex8ySsN8Ob4`. Sections work too: `/#commentator`.

**The menu** (one pick per job) is written by hand in `public/index.html`. The running times and the two
extra videos under each pick fill themselves in. **The waffle** gets a new square with every upload.
All the styling is in `public/style.css`.

`before-upgrade/` is the site as it was before the 16 December redesign. It stays on this computer.
