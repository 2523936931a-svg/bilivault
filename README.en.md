# BiliVault · Offline Archive for Bilibili Videos, Danmaku & Comments

[简体中文](README.md) | English

[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/2523936931a-svg/bilivault)](https://github.com/2523936931a-svg/bilivault/releases)
[![CI](https://github.com/2523936931a-svg/bilivault/actions/workflows/ci.yml/badge.svg)](https://github.com/2523936931a-svg/bilivault/actions/workflows/ci.yml)
[![Demo](https://img.shields.io/badge/demo-bili.wcjjws7699.cv-ff6699)](http://bili.wcjjws7699.cv/)

BiliVault downloads a Bilibili video together with its **danmaku (bullet comments), comment section
(including nested replies, usernames, avatars, levels, VIP badges, IP regions and likes)** and rebuilds
it as a **pixel-faithful, desktop-style Bilibili video page** you can browse completely offline.
When the original video gets taken down, the archived page keeps working as if nothing happened.

- Pure Python standard library scraper (no `requests` / `protobuf` required); everything is stored in SQLite
- Generates a fully static `viewer/` folder — open `index.html` directly or host it on GitHub Pages / Cloudflare Pages
- Re-running `add` on the same video performs an **incremental snapshot**: new items are inserted, missing items are marked as *gone* but **never deleted**
- Uses local `yt-dlp` + `ffmpeg` to save the video itself (optional: `--no-video`)
- Built-in browser-side comment crawler as a fallback when Bilibili rate-limits the direct API (HTTP 412)
- `search` across every archived comment & danmaku, and `doctor` for a one-shot health check

![Offline video page](docs/screenshot-video.png)

![Archive library](docs/screenshot-library.png)

![Dark mode](docs/screenshot-dark.png)

> Live demo (GitHub Pages): <http://bili.wcjjws7699.cv/>

## Why BiliVault?

| Feature | Typical downloader | BiliVault |
|---|---|---|
| Video file | ✅ | ✅ via local `yt-dlp` (720P/1080P cap, or `--no-video`) |
| Danmaku | Exported as .xml / .ass | ✅ Rendered on the player itself: on/off switch, font/speed/blocklist, search highlight, density heat bar |
| Comments | Usually not saved | ✅ Top-level + nested replies, avatars, levels, VIP, IP region, UP interactions; search, sort, time filter |
| After takedown | Only a bare file remains | ✅ `sync` marks the video as *taken down*; the snapshot page stays intact |
| Re-scraping | Overwrites | ✅ Incremental snapshots: new items added, missing ones marked *gone* forever |
| Browsing | A folder + a player | ✅ Bilibili-style video page + library homepage (search, tags, random, resume progress, dark mode) |
| Full-text search | — | ✅ `bilivault search <keyword>` across comments and danmaku of all archives |
| Publishing | — | ✅ One-command `deploy` to GitHub Pages, with hardlink deduplication on the same disk |

> Downloaders save the *file*. BiliVault preserves the *page*.

## Contents

- [1. Quick Start](#1-quick-start)
- [2. What the Viewer Restores](#2-what-the-viewer-restores)
- [3. Hitting HTTP 412?](#3-hitting-http-412)
- [4. Project Layout & How It Works](#4-project-layout--how-it-works)
- [5. Data Notes & Limits](#5-data-notes--limits)
- [6. Development & Tests](#6-development--tests)
- [7. Deploy to GitHub Pages](#7-deploy-to-github-pages)
- [8. Roadmap](#8-roadmap)
- [9. Contributing](#9-contributing)
- [10. Disclaimer & License](#10-disclaimer--license)

## 1. Quick Start

Requirements: Python 3.10+ (stdlib only); optional `yt-dlp` + `ffmpeg` on `PATH` for video downloads.

```bash
git clone https://github.com/2523936931a-svg/bilivault.git
cd bilivault
pip install -e .        # optional: installs the `bilivault` command (same as `python -m bilivault`)
```

You can also skip installation and run `python -m bilivault ...` from the project root.

```powershell
python -m bilivault add BV1oxmZz4EPL              # scrape video + danmaku + comments and build the viewer
python -m bilivault add BV1aaa BV1bbb --no-video  # multiple videos, comments & danmaku only
python -m bilivault add BV1xxx --page 2           # multi-part video: scrape part 2 (saved as video_p2.mp4)
python -m bilivault add BV1xxx --max-height 720   # shrink video when it exceeds GitHub Pages' 100 MB file limit
python -m bilivault build [BV]                    # rebuild viewer/ from SQLite (offline)
python -m bilivault list                          # list archives with saved counts
python -m bilivault search "keyword"              # search comments & danmaku across all archives
python -m bilivault doctor                        # check DB integrity, archive files and viewer
python -m bilivault sync [--limit N]              # refresh stats and detect taken-down videos
python -m bilivault export <BV> [--format md|json] [--top 100] [--with-danmaku]
python -m bilivault serve --port 8000             # local preview at http://127.0.0.1:8000/
python -m bilivault deploy                        # sync viewer/ -> _pages and push gh-pages
python -m bilivault import-browser <file.json|zip>  # import comments exported by the browser helper
```

`viewer/index.html` is the archive library; `viewer/v/<BV>/index.html` is an individual video page.

### Command Reference

| Command | Description | Useful options |
|---|---|---|
| `add <BV\|URL...>` | Scrape and build (re-run for incremental sync) | `--no-video`, `--page N`, `--max-height N`, `--max-pages N`, `--interval S` |
| `build [BV]` | Rebuild viewer from the database | omit BV = rebuild all |
| `list` | List archives with saved counts | — |
| `search <keyword>` | Search comments & danmaku across archives (case-insensitive for ASCII) | `--bvid BV`, `--scope all\|comment\|danmaku`, `--limit N`, `--json` |
| `doctor` | Check database integrity, archive files and viewer completeness | — |
| `sync` | Refresh metadata and detect taken-down videos (`notfound`) | `--limit N`, `--interval S` |
| `export <BV>` | Export Markdown / JSON | `--format md\|json`, `--top N`, `--with-danmaku`, `--out PATH` |
| `import-browser <json\|zip>` | Import browser-crawler JSON (or a zip of multiple JSONs) | `--bvid` |
| `serve` | Local HTTP preview | `--port N` |
| `deploy` | Sync `viewer/` → `_pages/` and push to GitHub Pages | `--dir`, `--branch`, `--message`, `--no-push`, `--no-git`, `--push-retries N` |

Global option: `--root <dir>` sets the project root (defaults to current directory).

### Optional Login Cookie

Anonymous access is enough for most videos. To raise rate limits, provide your logged-in cookie via:

- environment variable `BILIVAULT_COOKIE="SESSDATA=...; bili_jct=...; buvid3=..."`, or
- `config/cookies.txt` (one line with the full cookie string).

## 2. What the Viewer Restores

**Video page (`viewer/v/<BV>/index.html`)**

- Header, title, view/danmaku counters, publish time, UP card, like/coin/favorite/share stats, collapsible description, tags
- Custom player: local `video.mp4` + Canvas danmaku engine (scroll/top/bottom modes, colors & sizes, opacity, speed, on/off, playback rate, volume, fullscreen); cover placeholder when no video is saved
- **Danmaku switch**: player `弹 ✓` button, toggle in the danmaku-list header, and `D` shortcut stay in sync; the choice is remembered across pages (`localStorage`)
- **Danmaku settings** (persisted): opacity, font scale, speed, mode toggles, colorful toggle, blocklist
- **Density heat bar** above the progress bar and hover time bubble
- **Shortcuts**: Space play/pause, ←/→ seek 5s, ↑/↓ volume, M mute, D danmaku, F fullscreen
- **Toolbox**: capture frame with danmaku overlay (PNG, needs http(s)), picture-in-picture, wide mode, loop
- **Resume progress**: remembers where you left off
- **Danmaku list**: search by text or sender hash with highlight, optional "player shows only matches", type counts, click to seek, gone items dimmed
- **Comments**: pinned / hottest / newest / most-liked sorting, **time range filter** (all / 7d / 30d / 1y), "UP only", search with highlight, pagination, emoji images, level & VIP badges, UP liked/replied markers, IP region
- **Replies**: 3 → 20 → all folding, `回复 @user` labels, deleted footprints marked unavailable
- **User card**: click any avatar/name to see their comment count in this video, total likes, IP region and first appearance
- **Dark mode**: one-click theme toggle (remembered, or `?theme=dark` / `?theme=light`)
- "Up next" other archives, "About this archive" (collection time, counts, sync history), export comment JSON / danmaku CSV, back-to-top
- Responsive: right column stacks below on ≤1120px, player controls simplify on ≤480px

**Archive library (`viewer/index.html`)**: card grid, summary stats, live search (title / UP / BV / tag) with clear button, clickable tags, sorting, status filter, "random archive", filter counter, resume progress bar + "last watched mm:ss" on cards, dark mode, `?q=` deep link.

## 3. Hitting HTTP 412?

Aggressive scraping can trigger `HTTP 412` followed by stub responses (2–3 comments with `is_end=true`).

- The Python client cools down and retries on 412; `cli.py` detects obviously truncated first pages and aborts instead of marking comments as *gone*.
- Top-level comment pages are flushed to `data/<title_BV>/comments_raw.jsonl` after every page; simply re-run `add` to resume. Reply caches live in `data/<title_BV>/sub_cache/<rpid>.json`.
- **Fallback: browser crawler** — open the video page, paste [`tools/browser-crawl.js`](tools/browser-crawl.js) into the DevTools console; it crawls every top-level comment and nested reply using the page's own session and downloads `bilivault-<BV>-comments.json`. Then:

```bash
bilivault import-browser ~/Downloads/bilivault-BV1xxxxxxxxx-comments.json
bilivault add BV1xxxxxxxxx
```

Multiple exported JSON files can be zipped and imported at once: `bilivault import-browser batch.zip`.
See [`docs/browser-crawl.md`](docs/browser-crawl.md) (Chinese) for details.

## 4. Project Layout & How It Works

```mermaid
flowchart LR
    A["Bilibili API<br/>view · seg.so · reply"] --> B["api.py<br/>fetch & normalize"]
    B --> C[("archive.db<br/>SQLite snapshots")]
    B --> D["data/<br/>video · covers · avatars · emotes"]
    C --> E["render.py<br/>build static site"]
    D --> E
    E --> F["viewer/<br/>library + video pages"]
    F -->|deploy| G["GitHub Pages / any static host"]
```

```
bilivault/                 # Python package
  api.py                   # Bilibili API client: view, protobuf danmaku, cursor comments, replies
  store.py                 # SQLite schema + queries + full-text search
  fsutil.py                # hardlink dedup helpers (fallback to copy across volumes)
  render.py                # static site generator
  cli.py                   # CLI entry (add/build/list/search/doctor/serve/deploy/sync/export/import-browser)
  viewer_assets/           # HTML/CSS/JS templates for the viewer
tools/browser-crawl.js     # in-browser comment crawler (HTTP 412 fallback)
tests/test_smoke.py        # offline unit tests (unittest, no network)
docs/                      # browser-crawl guide + screenshots
data/<title_BV>/          # cover.jpg, up.jpg, video.mp4, emotes.json, comments_raw.jsonl, sub_cache/
archive.db                 # main SQLite database (comments are never deleted, only marked gone)
viewer/                    # generated static site
_pages/                    # local working copy of the gh-pages branch (created by deploy)
```

**Hardlink deduplication**: on the same volume, files in `viewer/` and `_pages/` are hardlinks to the
originals in `data/`, so three paths share one copy on disk. Cross-volume setups automatically fall back to copies.

## 5. Data Notes & Limits

- **Comments**: top-level comments are paged through the "hot" cursor; all replies are fetched per comment (using the inline preview when complete). Stored fields include rpid, UID, nickname, avatar, level, sex, VIP status, message, timestamp, likes, reply count, IP region, UP liked/replied flags.
- **Danmaku**: fetched from `x/v2/dm/web/seg.so` protobuf segments (6 minutes each). Bilibili only returns a CRC32 hash of the sender UID — usernames cannot be recovered.
- **Multi-part videos**: default is part 1; use `--page N` to archive another part (video saved as `video_pN.mp4`; the viewer embeds `video.mp4`). Comments are video-level.
- **Takedown detection**: `python -m bilivault sync` refreshes metadata; inaccessible videos are marked `notfound`, shown as "已下架 · 本地快照" while keeping all archived data.
- **Incremental semantics**: re-running `add` inserts new items and marks missing ones `gone_at`; nothing is deleted from the database.
- **Compliance**: comments contain other users' public info and videos/danmaku are copyrighted. Personal offline backup is fine; evaluate privacy and copyright carefully before making an archive public. Do not use commercially or as a video download service.

## 6. Development & Tests

```bash
python -m unittest discover -s tests -v     # offline smoke tests
python -m bilivault --help                  # CLI help
python -m bilivault doctor                  # health check
```

`tests/test_smoke.py` covers danmaku XML parsing, comment normalization, `import-browser` (single / zip / bad input), SQLite storage and `gone` markers, viewer rendering, `list`/`export`, `search`/`doctor`, and hardlink dedup utilities. CI runs compile checks and tests on Python 3.10 / 3.12 / 3.13, plus a wheel build & install check.

## 7. Deploy to GitHub Pages

- `main`: source code (no data/site).
- `gh-pages`: generated `viewer/` site (with `.nojekyll` and `CNAME`).
- Demo: <http://bili.wcjjws7699.cv/> · <https://2523936931a-svg.github.io/bilivault/>

```powershell
python -m bilivault build      # 1) rebuild viewer/
python -m bilivault deploy     # 2) sync to _pages and push gh-pages
```

`deploy` preserves `.git`, `CNAME` and `.nojekyll`, commits changes and pushes to `origin gh-pages`;
use `--push-retries N` for flaky networks, `--no-push` to commit only.

## 8. Roadmap

- [ ] Scraper: `--part all` to archive every part's danmaku and video
- [ ] Data: batch import from favorites / UP uploads (requires login cookie)
- [ ] Data: incremental sync for nested replies
- [ ] Viewer: seek-to-match for danmaku keywords, playlists
- [ ] Release: automated PyPI publishing
- [x] Viewer: dark mode, comment time filter, danmaku search highlight & match-only playback, persistent danmaku switch
- [x] Library: clickable tags, random archive, resume progress
- [x] Data: zip import for `import-browser`
- [x] Tooling: cross-archive `search`, `doctor` health check
- [x] Docs: English README
- [x] Mobile responsive layout

## 9. Contributing

Issues and pull requests are welcome. Please read [`CONTRIBUTING.md`](CONTRIBUTING.md) and run
`python -m unittest discover -s tests -v` before submitting a PR. If you just want to share the tool,
send the repository link or the [Releases](https://github.com/2523936931a-svg/bilivault/releases) page —
note that the `gh-pages` branch is the demo site and contains a few sample archives; clone only `main`
(or download the source archive) if you just want the tool.

## 10. Disclaimer & License

[MIT License](LICENSE). For personal learning and offline backup only. Respect Bilibili's terms and
creators' copyright. Do not use commercially or provide video downloads to others.