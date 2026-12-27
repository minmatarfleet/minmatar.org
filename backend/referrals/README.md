Overview
========
API for referral links. Alliance members can create themselves referral links to various
alliance tools and wiki pages, and then share them through in-game channels etc. The
APi will then track the number of unique clicks on the link per member.

How it works
============
- The share icon beside a page's title copies the page's address with `?ref=<user id>`.
- The website posts each visit to such a link to `/api/referrals` (server to server, with the shared secret). One visitor
  counts once per page, and a pilot's own visits don't count.
- `ReferralClick.page` is the sitemap slug of one of the site's own pages (`fitting.list`), or the address of a page about
  one thing (`/ships/fittings/normal/12/`). `frontend/app/src/helpers/share_pages.ts` decides which.
- `/api/referrals/stats` lists the signed-in pilot's pages, most viewed first. `pages.py` gives the addresses a type and a
  name, with the same access checks as the page itself: a page the pilot can no longer open shows only its type.
