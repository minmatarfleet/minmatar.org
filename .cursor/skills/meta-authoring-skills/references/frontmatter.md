# Frontmatter fields and platform notes

All four platforms read the open Agent Skills format (agentskills.io). To stay portable, this repo uses only the fields from the shared spec, and puts repo-specific data under `metadata`.

| Field | Required | Rules |
|---|---|---|
| `name` | yes | 1–64 chars, `a-z`, `0-9`, single hyphens. Must equal the folder name. |
| `description` | yes | ≤ 1024 chars. What it does, plus "Use when ...". Plain text on one line. |
| `license` | no | e.g. `MIT`. |
| `compatibility` | no | Free text on environment needs (e.g. "needs Python 3 and network access"). |
| `allowed-tools` | no | Experimental, and platforms differ on it. Avoid it in base skills. |
| `metadata` | no | Free-form map. This repo requires `metadata.version` (semver), and uses `learnings` (comma-separated learning ids) and `updated`. |

## Repo-specific parsing limits

`scripts/skills.py` parses a deliberately small YAML subset so that it needs no dependencies:

- `key: value` on one line (quotes are optional).
- One level of nesting under a key with no value (e.g. `metadata:`).
- No multi-line strings or anchors. In `SKILL.md`, write lists as comma-separated strings (`learnings: "a/b/c, d/e/f"`) so every platform reads them as plain strings. Learnings, sources and hooks (which only this repo reads) may use inline `[a, b]` lists.

## Platform quirks

- **Gemini CLI** discovers skills only one folder deep, so keep `skills/<name>/SKILL.md` flat. Don't add category subfolders.
- **Cursor** also reads `.claude/skills` and `.agents/skills`, so in a repo that has both, it may list a skill twice. This is harmless.
- **Claude Code** supports extra frontmatter fields (e.g. `disable-model-invocation`). Leave them out of base skills. A consuming repo can add them if it needs them.
- Discovery paths per platform are kept in `platforms.json` at the repo root.
