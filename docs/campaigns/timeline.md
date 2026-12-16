# Campaign timeline and notice

A campaign's Overview can show how it came about, and a notice each visitor sees once. Both are set in
**Settings › Basics**.

## Timeline

- **Lead-up phases** are the events before the campaign: each has a start and end (EVE time), a title (up to
  120 characters) and a short description (up to 300). They are stored oldest first in `Campaign.phases`.
  Saving replaces the whole list.
- **The campaign's own phase** is always last. It runs on the campaign's Starts and Ends, so moving the campaign's
  dates moves it too. Its title (`phase_title`, defaulting to the campaign's name) and description
  (`phase_description`) are set under the lead-up phases.
- When there is no lead-up phase and no phase title, `phases` is empty and the Overview keeps its plain
  Starts / Ends / Length row.
- The phase running at the time of the request gets the Now tag.

The campaign detail (`GET /api/campaigns/{slug}`) sends the whole timeline as `phases`, the campaign's own phase
with `campaign_dates: true`. The settings read (`GET /api/campaigns/{slug}/settings`) sends only the lead-up phases,
plus `phase_title` and `phase_description`. Anyone who can open the campaign's Overview sees the timeline; the
Upcoming Campaign view of an undisclosed campaign does not.

## Notice

`notice_title` and `notice_md` (Markdown) open a dialog the first time a visitor opens the Overview. Got it, the
close button, Escape or a click outside dismisses it, and the browser remembers that per campaign and notice
text, so editing the notice shows it to everyone again. An empty title means no notice.

Code: `backend/campaigns/endpoints/patch_settings.py` (`_apply_timeline`),
`backend/campaigns/endpoints/serializers.py` (`timeline_out`),
`frontend/app/src/components/blocks/CampaignTimeline.astro`, `CampaignNotice.astro`, and the Basics section of
`frontend/app/src/pages/partials/campaign_settings_component.astro`.
