# EVE Alliance Recruitment Scout

An agent skill (Claude Code or Cursor) for finding pilots who are **looking for a corporation**,
routing them to the right corp, and drafting short, human outreach replies.

**The skill is the product.** `SKILL.md` defines workflow, routing and the
send-shape. `voice.md` defines how a reply sounds, with real sends next to
scout drafts that had to be rewritten. `examples.md` stores routing and
send-shape corrections as they accumulate.

`scripts/` provides **single-purpose fetchers** the agent can run à la carte —
not a monolithic pipeline.

Built around [Minmatar Fleet Alliance](https://my.minmatar.org/) as the reference
implementation.

## What it does

**Agent (primary):**

1. Pre-scout: corp profiles from `api.minmatar.org`, recent `u/MinmatarFleet` ads,
   recent AARs / capital videos from `u/BearThatCares`, the newest uploads on
   the alliance YouTube channels
2. Scout: find LFC posts on Reddit and EVE Forums
3. Judge each thread: replied from this tool, replied by another alliance
   recruiter, or open. Another recruiter's reply only closes the thread when it
   already pitches the right corp
4. Route to a corp, pick the video that fits the post, draft outreach

**Scripts (optional):** run only the fetchers you need. No keyword filtering.

## Scripts

| Script | Purpose | OAuth? |
|--------|---------|--------|
| `fetch_corporations.py` | Corp profiles from public API | No |
| `fetch_recruitment_ads.py` | `u/MinmatarFleet` ads (default 30d) | Yes |
| `fetch_proof_media.py` | `u/BearThatCares` AARs / capital videos (default 45d) | Yes |
| `fetch_videos.py` | Newest uploads on the alliance YouTube channels (default 180d) | No |
| `fetch_reddit.py` | Raw subreddit `/new` (default 7d) | Yes |
| `fetch_forums.py` | Forum recruitment-center latest (default 7d) | No |
| `match_corp_ads.py` | Map ad URLs → corp names | No |
| `track_outreach.py` | Register a reply's tracking code; read click stats | No (`MINMATAR_API_TOKEN`) |

Shared helpers live in `scout_lib.py` (not invoked directly).

## Quick start

```bash
cd .claude/skills/fl33t-recruitment-scout
pip install -r requirements.txt

# Load Reddit credentials from backend/.env (local only — never commit)
set -a && source ../../../backend/.env && set +a

python scripts/fetch_corporations.py --json
python scripts/fetch_recruitment_ads.py --days 30 --json
python scripts/fetch_proof_media.py --days 45 --json
python scripts/fetch_videos.py --json
python scripts/fetch_reddit.py --days 7 --json
python scripts/fetch_forums.py --days 7 --json
```

### Recruitment Reddit account

Corp recruitment ads are posted by **`u/MinmatarFleet`** on `r/evejobs`.

Browse manually: https://www.reddit.com/user/MinmatarFleet/submitted/

### Proof media (AARs / capital videos)

Recent battle reports and capital fight videos are pulled from
**`u/BearThatCares`** submissions (configurable via `reddit.proof_accounts`).

Browse manually: https://www.reddit.com/user/BearThatCares/submitted/

### Videos (YouTube)

Every r/evejobs and forum reply carries one video, picked for what the post
asks about. `fetch_videos.py` lists the newest uploads on the channels in
`youtube.channels` from their public feeds (no API key, newest 15 per channel),
and the agent keeps the "Video shelf" in `SKILL.md` current from that list.

Browse manually: https://www.youtube.com/@MinmatarFleet/videos and
https://www.youtube.com/@FayeVaelent/videos

## Configuration

`config.json` tells the fetchers where to look. Triage and routing live in the skill.

| Field | Purpose |
|-------|---------|
| `api_base_url` | Base URL for corporation API |
| `corporation_types` | Corp groups to load (`alliance`, `associate`, etc.) |
| `reddit.recruitment_account` | Recruitment Reddit user (`MinmatarFleet`) |
| `reddit.proof_accounts` | Reddit users for AAR / capital video pre-scout |
| `reddit.scout_accounts` | Accounts this tool's replies are posted from; a reply from anyone else in the alliance does not close a thread by itself |
| `youtube.channels` | Alliance YouTube channels (handle and channel id) for `fetch_videos.py` |
| `reddit.subreddits` | Subreddits for raw `/new` fetch |
| `forums.recruitment_center_category` | Forum category slug |
| `discord_invite` | Invite link for outreach closers (skill only) |
| `tracked_links.targets` | Click-tracked link targets (`my.minmatar.org/go/<code>/<target>`) |
| `proof_videos.shelf` | Videos to pick from, one per r/evejobs and forum send, matched to the post; not on r/eve |
| `proof_videos.fallback` | Bring Fun Shit — when nothing on the shelf fits |
| `proof_aars` | Current billion-ISK AARs (rotate when a new one posts) |
| `proof_pages` | Warzone report, Amamake market report, corp directory, freight, optional sieges |

On r/eve the reply is one of those reports or a kit AAR. The corporation pitch stays on r/evejobs and the forums.

### Reddit OAuth

Agents read Reddit through the `reddit` MCP server (`docs/auth/agent-reddit-access.md`), which needs no Reddit
credentials here. The scripts are the fallback; load these from **`backend/.env`** before running them:

- `REDDIT_CLIENT_ID`
- `REDDIT_SECRET`
- `REDDIT_USERNAME`
- `REDDIT_PASSWORD`

```bash
# from repo root, or use ../../../backend/.env when cwd is this skill folder
set -a && source backend/.env && set +a
python scripts/fetch_reddit.py --json
```

`fetch_corporations.py`, `fetch_forums.py` and `fetch_videos.py` work without OAuth.

### Click tracking

Discord and my.minmatar.org links in each reply point at
`https://my.minmatar.org/go/<code>/<target>`, which counts the click and
redirects. The link text stays the real URL. `track_outreach.py` registers a
reply's code and reads click stats; it needs `MINMATAR_API_TOKEN` (your
`auth_token` cookie from my.minmatar.org, for a user with the
`recruitment.scout` feature). Add it to `backend/.env` locally; never commit it.

```bash
python scripts/track_outreach.py register --surface forums \
  --thread https://forums.eveonline.com/t/... --prospect "Pilot Name" --seat L3ARN
python scripts/track_outreach.py stats --days 30
```

Click counts per reply are also in Django admin under Recruitment → Scout outreach.

## Agent usage (Claude Code or Cursor)

```
Run the alliance recruitment scout for the past 7 days
```

The agent follows `SKILL.md` and runs whichever scripts (or manual fetches) fit the task.

## License

Publish under your open source license of choice.
