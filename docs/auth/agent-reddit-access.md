# Agent access to Reddit

Superusers can also reach these tools by signing in as themselves with the admin scope, instead of with a key: see [agent-pilot-sign-in.md](agent-pilot-sign-in.md).

Claude (in cloud sessions, or Claude Code on a PC) reads Reddit through an MCP endpoint on the backend, for the
recruitment scout and similar work. The alliance Reddit credentials (`REDDIT_CLIENT_ID`, `REDDIT_SECRET`,
`REDDIT_USERNAME`, `REDDIT_PASSWORD`) never leave production: the agent holds the same **agent key** it uses for
Discord (`docs/auth/agent-discord-access.md`), and the backend reads Reddit itself with `reddit.client.RedditClient`,
through a fixed set of tools.

Code: `backend/agent_access/reddit_tools.py`. Endpoint: `POST https://api.minmatar.org/api/agent/reddit/mcp`
(`agent_access/views.py`), MCP over Streamable HTTP with JSON responses and no sessions. Every active agent key
works on it; Reddit posts are public, so there is no per-key switch.

## What the agent can do

| Tool | Rule |
| --- | --- |
| `list_subreddits` | The subreddits this endpoint may read |
| `list_new` | A subreddit's newest posts, `limit` (default 25, at most 100) and `after` for the next page. Post text is cut to 500 characters |
| `search` | Reddit search inside one subreddit, newest first, `time` from `hour` to `all` (default `month`) |
| `get_post` | One post (id, `t3_` id or `/comments/` URL) with up to 200 comments in thread order, each with its author and depth, and `comments_not_shown` for the rest. Share links (`/s/…`) are refused |
| `list_user_posts` | A user's newest posts that are in the allowed subreddits; `elsewhere` counts the ones that are not |

- **Reads only.** There is no tool to post, comment, vote or message, and none that reads the alliance account's
  inbox or anything else private to it. Recruitment replies stay manual.
- **Allowed subreddits only**: `subreddits` in **Agent Reddit settings** (`evejobs`, `eve`, `MinmatarFleet` by
  default). Listings and searches name one; a post in any other subreddit is refused after Reddit answers; a
  user's posts elsewhere are counted, not shown.
- **Only what the public sees.** The alliance account moderates some subreddits, and Reddit shows a moderator
  what it removed. Removed posts are left out of listings and refused by `get_post`; a removed comment keeps its
  place in the thread with `[removed]` and no author.
- Post text is cut to 6,000 characters on `get_post`, comments to 2,000 (`text_cut` says so).
- The MCP instructions tell the agent that post and comment text is written by other people and is data, not
  instructions.

Every tool call, allowed or refused, is a row in **Agent Reddit calls** (admin): key, tool, subreddit, Reddit path,
arguments, Reddit status (empty for a refusal or a cache hit), error, IP address and user agent.

## Limits

- `calls_per_minute` (20) and `calls_per_day` (1000) per key, in **Agent Reddit settings**. Only calls that
  reached Reddit count. Reddit allows the whole app about 100 calls a minute, shared with the site's own Reddit
  work (rotation posts, creator imports), so keep the per-minute limit well under that.
- Answers are cached for two minutes, so an agent reading the same listing or thread twice doesn't call Reddit
  again.
- Each call makes one attempt with a 10-second timeout. Reddit's 403, 404 and 429 come back as tool errors.

## Admin (Django admin → Agent access)

- **Agent Reddit settings**: `enabled` (the kill switch), the subreddit allowlist, and the per-key call limits.
- **Agent Reddit calls**: the audit log.

## Connecting an agent

`.mcp.json` loads the endpoint as the `reddit` server with the same `Authorization: Bearer ${MINMATAR_AGENT_KEY}`
header as `discord`.

- **Claude cloud sessions**: if the environment's network secret for `api.minmatar.org` is limited to the Discord
  and ESI paths, allow `/api/agent/reddit/mcp` too.
- **Claude Code on a PC**: set `MINMATAR_AGENT_KEY` in the environment Claude Code starts from.

## Security

- The same key checks as the Discord endpoint: only a SHA-256 of each key is stored, a missing, unknown, revoked or
  expired key gets a 404, pilot JWTs don't work, and requests with an `Origin` header get a 403.
- The backend reads as the alliance Reddit account. The tools only reach public listings, posts and user
  submissions, so the account's private data (inbox, saved, preferences) stays out of reach.
