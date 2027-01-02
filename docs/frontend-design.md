# Frontend Design & Methodology

Source of truth for building and editing the web frontend (`frontend/app/`). AI agents and humans must follow these rules so new UI matches the existing design system. Scope: the Astro web frontend only. The mobile Expo app has its own conventions.

## Tech stack

| Concern | Choice |
| --- | --- |
| Framework | [Astro 7](https://astro.build/) (SSR, `@astrojs/node` standalone) |
| Styling | Scoped SCSS per component (`<style lang="scss">`) + Tailwind v4 utilities (`@tailwindcss/vite`) |
| Design tokens | CSS custom properties under `src/styles/properties/` |
| Layout | Every-Layout-style composition components in `src/components/compositions/` |
| Interactivity | Alpine.js (minor local UI) + htmx (server-driven state/partials) |
| Typing | TypeScript strict (`strictNullChecks`), shared types in `src/types/` |
| Tests | Vitest (`npm run test`) |

Path aliases (see `tsconfig.json`): `@components/*`, `@layouts/*`, `@dtypes/*` (`src/types/`), `@helpers/*`, `@i18n/*`, `@api/*`, `@json/*`, `@markdown/*`, `@images/*`, `@/*`.

## 1. Interactivity & state management (primary rule)

This is the reason this spec exists. Recent changes introduced Alpine `fetch()` callers that duplicate server data client-side; that pattern is **forbidden** going forward.

### htmx owns all server state

- Any data fetching, mutation, partial re-render, or DOM update that reflects server state is handled **server-side via htmx**:
  - `hx-get` / `hx-post` / `hx-put` / `hx-patch` / `hx-delete` on the element that triggers the exchange
  - `hx-swap` (`innerHTML`, `outerHTML`, `transition:true`) and `hx-swap-oob="true"` for out-of-band updates to `id`-targeted nodes
  - Server-rendered partials live under `src/pages/partials/*_component.astro` and are requested via `PARTIAL_URL` constants
- Partials redirect with `partial_redirect(Astro.request, url)` and send visitors without a session to login with `login_redirect(Astro)` (`@helpers/http_responses`). For htmx requests they answer `HX-Redirect`, so htmx navigates the window instead of swapping the redirect target into the fragment, and login returns to the page (`HX-Current-URL`), not the partial. Never `Astro.redirect()` from a partial.
- The server renders the resulting HTML; the client never reconstructs DOM from JSON.
- Swapped-in partials are wired up globally (`src/helpers/swap_init.ts`, loaded by `FooterScripts`/`GuestsFooterScripts`): htmx processes what it swaps, `Alpine.initTree` runs on the swap target, and one tippy delegate gives every `[data-tippy-content]` element a tooltip on first hover/focus. A swap whose target left the document while its request was in flight (a poll racing a form that replaced the same element, or a navigation) is dropped, so an `outerHTML` poll and forms can target the same element without a per-page guard. Scripts in swapped content are run by htmx alone: the ClientRouter skips them, and htmx skips one that was taken out before it settled. Don't add per-page `htmx:afterSwap` re-init scripts, and don't `htmx.process()` swapped content: re-processing an `hx-trigger="load"` element fires its request again. Call `htmx.process()` only on markup Alpine creates itself (`x-teleport`, `x-if`/`x-for` templates), as `DialogButton` and `Dropdown` do.
- Load a partial into a page with `LazyPartial` (`src/components/blocks/LazyPartial.astro`): `url`, `trigger` (`load` or `reveal`), `swap`, and a skeleton as its children. It sets `hx-target="this"` (so it never inherits a surrounding form's target inside a `DialogButton`) and clears `aria-busy` after the request.
- A partial's own CSS, and the CSS of components only the partial renders, reaches the page through `src/helpers/htmx_partial_styles.ts` (htmx drops the leading `<link>`/`<style>` tags of a partial response). The page does not need to render a component just to ship its styles.
- Disable a button while its request runs with `hx-disabled-elt="this"`.
- `hx-push-url`, `HX-Push-Url` and `HX-Replace-Url` change the address bar, but the ClientRouter owns the history. htmx's own history is off (`src/helpers/htmx_history.ts`, the `htmx-config` meta in `HeadScripts`/`GuestsHeadScripts`): htmx keeps no snapshots of the page, and the URL it pushes or replaces becomes an ordinary ClientRouter entry, so Back and Forward fetch the page like any other navigation. htmx's snapshot was the HTML Alpine had rendered, and writing it back into `<body>` on Back threw "`item` / `expanded` / `more_hidden` is not defined" (#3594). Don't turn htmx history back on.

### Alpine is for minor, local interactivity only

Use Alpine for transient **UI-only** state that requires no server data:

- Toggles, collapsibles (`x-show`, `x-collapse`), accordions
- Filters that operate on already-rendered DOM
- Dialog / modal open-close, focus trapping (`x-trap`), `aria-hidden` toggling
- Small view-layer state like `expanded`, `modal_open`, `tab`/`active`

A component that starts a timer keeps its id (`this.timer = setInterval(...)`) and clears it in `destroy()`, which Alpine runs when htmx or a page swap removes the element. The Rust stories test fails a story that leaves an interval running.

### Forbidden

- ❌ Alpine calling endpoints: no `fetch()` / axios / `$nextTick(fetch...)` inside `x-data` for server data.
- ❌ Holding server data in Alpine state and driving DOM updates from it.
- ❌ Client-side rendering of server records (cards, tables, lists) from fetched JSON.
- ❌ Duplicating server data that already exists in an htmx partial.

If data must change the DOM, use an **htmx partial + OOB swap** instead.

### Where `x-data` factories live

A factory that `x-data` calls (`x-data="landing_rotator(4, 7000)"`) is defined on `window` in a `<head>` partial loaded before `AlpineCdn`: `LandingAlpine` and `LearningAlpine` in `HeadScripts` (and `GuestsHeadScripts` for a page a guest page links to). Never define it in an `is:inline` script in the page body: on a ClientRouter soft navigation Alpine inits the swapped-in `x-data` before those scripts run, so every expression in it fails and the markup renders empty (MINMATAR-FRONTEND-KS). The `alpine_factory_in_body` conventions rule fails on it.

### Migration

Existing Alpine `fetch()` callers predate this rule and must be migrated to htmx partials opportunistically:

- `src/components/blocks/LoyaltyOrderBook.astro`
- `src/components/blocks/guides/PageProgressTracker.astro`
- `src/components/blocks/PushNotifications.astro`
- `src/components/partials/LearningAlpine.astro` (with `src/helpers/learning/localStore.ts`)
- `src/components/partials/NotificationPreferencesAlpine.astro`
- `src/pages/industry/orders/planner.astro`

Until then, a caller that acts as the signed-in pilot calls the same-origin route `/api/session/<path>`
(`src/pages/api/session/[...path].ts`), never the API with a token. The route reads the httpOnly `auth_token` cookie
and forwards only the calls it lists (`SESSION_CALLS`); add a call there before a script makes it. Components pass a
`signed_in` boolean, never the token: `testing/conventions/session_token_markup.test.ts` fails on a component, page or
partial that renders `auth_token` into markup or client config. The one exception is the account page's Auth token row:
its Get token button loads `frontend/app/src/pages/partials/auth_token_component.astro` with htmx, so the token is in the page only after the pilot
asks for it.

These render server records client-side from JSON embedded in `x-data` (`x-for` over assets/blueprints) and must move to server-rendered partials with htmx filtering:

- `src/pages/character/assets.astro` with `AssetsListAlpine`, `AssetsBlockAlpine`, `AssetLocationItemAlpine`, `AssetItemAlpine` (render through `src/pages/partials/assets_list_component.astro`)
- `src/pages/industry/blueprints.astro` and `src/pages/industry/blueprints/copies.astro` with `BlueprintTableAlpine`, `BlueprintTableItemAlpine` (render through `src/pages/partials/blueprints_component.astro`)

Migration pattern: move the rendering logic into `src/pages/partials/*_component.astro`, expose a `PARTIAL_URL`, and trigger it with `hx-get`/`hx-post` + `hx-swap`, using `hx-swap-oob` for independent regions.

## 2. Naming conventions

- **snake_case** for props, variables, functions, CSS custom properties, and files.
  - ✅ `padding_inline`, `min_item_width`, `row_gap`, `max_width`, `cover_image`
  - Some legacy components use camelCase (e.g. `minHeight`, `noPad`); **new code uses snake_case**.
- **PascalCase** for TypeScript **interface names** (`PageCoverOptions`, `FleetUI`, `CorporationBasic`) and **data types / type aliases** (`ButtonColors`, `ButtonSizes`, `TagColors`, `spaces`).
- Component files: `Name.astro`, one component per file.
- Partial pages: `snake_case_component.astro` under `src/pages/partials/`.
- Bracket group classes use `[ lowercase-hyphenated ]` (see component conventions).

## 3. Design tokens

Never hardcode colors, spacing, type sizes, or fonts. Use the tokens below, which are defined in `src/styles/properties/` and loaded by `src/styles/base.scss`.

### Colors (`_colors.scss`)

```css
--fleet-yellow  #f1d9a0   --fleet-red  #b53620   --alliance-blue #2051B5
--militia-purple #7342B2  --green      #198754   --black #121212
```

- Color-blind overrides: `--fleet-red-blind #e8590c`, `--green-blind #0d6efd`. Applied automatically via `body.color-blind-mode` (do not hardcode the blind-safe color; toggle the token).
- EVE meta groups: `--tech-i`, `--tech-ii`, `--storyline`, `--faction`, `--officer`, `--deadspace`, `--tech-iii`, `--abyssal`.
- Security status: `--security-status-1` … `--security-status-null`.
- Semantic: `--foreground` (default `--fleet-yellow`), `--background` (black), `--component-background` (`rgb(25,25,25)`), `--highlight` (white), `--faded`, `--button-color`, `--form-color`, `--border-color`, `--border-color-hover`.
- Text colours: `--fleet-red-text`, `--green-text`, `--alliance-blue-text` (the colour mixed with white: red 75%, green 65%, blue 70%, at least 4.5:1 on the dark background in both modes). Use them for coloured text; use the plain token for fills, borders and badges. The `faint_text_colour` conventions rule fails on the plain token as text.
- Column headings: every table has the same ones, muted sentence-case text over a line, white with an arrow on the sorted column. `<DataTable>` and `<DataGrid>` set them; a table that can't use either has `@include table_heading.heading` from `src/styles/mixins/_table_heading.scss`. The `own_table_heading` conventions rule fails on a `thead th` or `.data-grid-head` rule with its own type or colour.
- Alpha tints: `--border-color` (white 0.05: rules, panel borders), `--border-color-hover` (0.1: stronger rules), `--faded` (0.5: secondary text), `--surface-sunken` (black 0.22: stat tiles).
- Tint ladder: a token over transparent uses `var(--tint-subtle)` 8%, `var(--tint-soft)` 15%, `var(--tint-medium)` 30%, `var(--tint-strong)` 45%, `var(--tint-bold)` 60%, `var(--tint-heavy)` 75% or `var(--tint-dense)` 90%, e.g. `color-mix(in srgb, var(--fleet-yellow) var(--tint-soft), transparent)`. The `tint_off_ladder` conventions rule fails on a literal percentage; `retired_token` fails on `--attention`, `--text-muted`, `--hairline*` and `--glow`.
- Warnings are `--fleet-yellow` (a yellow Tag, Badge or border with dark text, never yellow body text); success is `--green-text`; danger is `--fleet-red-text`.
- Any other alpha: mix a token instead of writing `rgba()`. The `alpha_literal` conventions ratchet fails on new white/black `rgba()` literals.

### Fonts (`_font-families.scss`, `_fonts.scss`)

| Token | Font | Use |
| --- | --- | --- |
| `--heading-font` | Norwester | Headings (uppercase), guide headings too (`--guide-display-font` points here) |
| `--button-font` | Montserrat | Buttons |
| `--badge-font` / `--tag-font` | Norwester | Badges, tags |
| `--countdown-font` | Qahiri | Countdowns |
| `--default-font` / `--content-font` | Montserrat | Body |

### Fluid scales (`src/styles/utopia/`)

- Space: `--space-3xs` … `--space-3xl`, plus one-up pairs (`--space-3xs-2xs` … `--space-2xl-3xl`) and custom `--space-s-l`. Full list is typed as `spaces` in `src/types/layout_components.ts`.
- Type: `--step--2` … `--step-5` (fluid `clamp()` values).
- ✅ Use `var(--space-s)`, `var(--step-1)`. ❌ Never use raw `px`/`rem` for spacing or type.

### Layout widths (`_layout.scss`)

`--max-content-width` (1920px), `--max-col-width` (72rem, the content column), `--page-gutter` (its edges, 16px on phones), `--page-aside-width` (20rem, the second column), `--page-content-gap`, `--page-bar-height`, `--max-text-width` (60rem), `--max-landing-width` (49rem), `--max-video-description-width`, `--component-padding-block`, `--component-block-gap`, `--sticky-top` (156px).

### Transitions (`_transitions.scss`)

`--fast-transition` (0.1s), `--normal-transition` (0.3s), `--slow-transition` (1s), `--slowest-transition` (8s cubic-bezier).

### Z-index (`_z-index.scss`)

Layered, additive chain. Never invent z-index values; derive from the chain:

```
--base-z-index (10000)
  └─ --header-z-index
      └─ --neocom-z-index
          └─ --backdrop-z-index
              └─ --dialog-z-index
                  └─ --page-finder-z-index
                      └─ --alert-z-index
                          └─ --dialog-close-z-index
                              └─ --tooltips-z-index
--sticky-z-index = --base-z-index
```

### Effects / transparency (`_effects.scss`)

Transparency utilities are classes, not tokens: `.light-transparency`, `.light-transparency-heavier`, `.transparency`, `.dark-transparency`, `.darker-transparency`, `.solid-transparency`. On mobile they render a solid background; at `≥980px` they apply `backdrop-filter: blur(...)`. Prefer these over hand-rolled `rgba` + blur.

### Phone top bar (`PhoneMenu.astro`)

Below 890px the Neocom sidebar is replaced by a fixed top bar (Menu, breadcrumbs, logo) and a full-screen menu, with its close button at the top left where Menu was. Both list the sections from `src/helpers/neocom.ts`: add a section there. The menu's sections shrink to fit the screen, down to 44px each; when they still don't fit, the last one showing is cut in half, so the list reads as scrollable (the `@container` steps assume at most eight sections: redo them when a ninth is added). The bar hides while scrolling down and returns on the way up, over the page. It sets two properties on `:root`:

- `--phone-bar-height`: the bar's height, unset on desktop and on pages without the bar. Use it with a fallback: `var(--phone-bar-height, 0px)`.
- `--phone-bar-offset`: the same height while the bar is over the scrolled page. An element that sticks to the top on phones uses `top: var(--phone-bar-offset, 0px)`, or the bar covers it.

## 4. Layout methodology

Compose layout from the primitives in `src/components/compositions/` instead of hand-rolling flex/grid per component. Each accepts design-token props (snake_case) and passes through extra attributes.

| Composition | Purpose |
| --- | --- |
| `Wrapper` | Page/block container: `padding_inline` (default `var(--space-2xl-3xl)`), `padding_block`, `max_width` (default `80rem`), `centered`, `neocom` (reserves space for the neocom sidebar) |
| `Grid` | Auto-fit grid: `row_gap`, `column_gap`, `min_item_width` (default `10rem`); `.grid-fill` switches to auto-fill. Uses `minmax(min(var(--min), 100%), 1fr)` |
| `FlexInline` | Horizontal flex row that wraps: `gap`, `justification` |
| `Flexblock` | Vertical flex column with child gutters (`gap` selects a `gap-*` class): `centered`, `first_element_gap`, `.push-bottom` on children |
| `FixedFluid` | Media-object: fixed-width first child (`width`) + fluid remainder; `fluid_first` reverses |
| `FluidFixed` | Fluid first child + fixed-width last child |
| `FlexInlineSiblings` | Two-child row that wraps: `shrinkable-sibbling` (`first` or `second`) shrinks down to `min-shink-width`, the other keeps its width; `gap` |
| `BlockList` | Vertical stack of full-width children with a uniform `gap` |
| `XFadeScroll` | Horizontal scroll region whose edges fade while there is more to scroll (`fade_size`, `flex`). Use it for wide tables and chip rows instead of a hand-rolled `overflow-x: auto` |

Rules:

- Prefer composing existing primitives over adding bespoke layout CSS.
- Pass spacing via tokens, not literal values.
- Reuse `Button`, `Badge`, `Tag`, `Input` etc. instead of restyling raw elements.
- A bordered panel is `ComponentBlock` (`src/components/blocks/ComponentBlock.astro`). `Card` is the picture card with hover actions (`CharacterCard`, `PictureCard`), not a general panel.
- `backend/app/tests/test_docs.py` fails when this table and `src/components/compositions/` disagree.

## 4.1 Shared blocks

Reach for these before building a variant of your own (all in `src/components/blocks/`):

| Block | Use it for |
| --- | --- |
| `DataGrid` | Grid "tables" of rows you render (`data-grid-row`, one child per column). Owns the header, the column template, sideways scroll and, with `stack`, the phone card captions (`data-label`). `variant`: `compact` (boards) or `ledger` (contract lists). |
| `RowList` | Older list-style rows (BlockList); not a column grid. |
| `campaigns/etherium-reach/CampaignDataTable` | Real `<table>` rendered from row data (CSV export, search); used by the war reports. |
| `StatCard` | Big-number stat: label, value, hint (`value`/`hint` slots for tooltips). |
| `ActionMenu` + `ActionMenuItem` | Every action dropdown. Items can be links (`href`), submit buttons, status lines (`text_only`) or two-step confirms (`confirm_label`). |
| `PageLayout` | The layout of every page: `list`, `item`, `form`, `guide` or `menu`. See below. |
| `PageHeading` + `PageHelp` + `PageFoot` | Every page header, its `?` help and the quiet links at the page foot. `PageLayout` draws them for you. |
| `PageBar` | The one bar at the foot of every page. `Viewport` renders it; a page only gives it something to show. See below. |
| `PageFormButton` | The button that sends a form, which the bar shows until it is on the screen. |
| `SectionTabs` + `SectionTabPanel` | Page-level tabs synced with the URL hash; `hash_aliases` maps deep-link prefixes to a tab. The default row is priority+: tabs that don't fit go into a "More" menu, and the active tab always stays in the row. A tab with `more: true` is always in the menu. |
| `HtmxPager` | Paging a partial: `total_pages` (Previous/Next) or `has_more` (Newer/Older). |
| `FilterChip` + `ChipGroup` | Filter chips over rendered content (`aria-pressed`) or filtered-view links (`aria-current`). A picked filter fills yellow, whatever it filters. Switching between views of the same thing (Basic and Advanced) is `variant="views"`: a yellow line under the open one. `variant="segmented"` is for a choice in a form. |
| `FilterLine` | The one line above a list: search, one row of filters, menus at the right end, sort. Describe the questions as `FilterSet`s over the page's Alpine state; it draws the chips, the menus, what happens when they don't fit, and the phone's drawer. Rules: `docs/design/search-and-filters/`. |
| `SearchField` / `FilterMenu` | The parts of `FilterLine`, for a list with only a search or only a menu. `SearchField` sends `input` when its X empties it. |
| `Switch` | The one on and off switch: a round track, green when on. `layout="row"` for a setting with a title and a description, `ManageSwitch` for one that saves when flipped in a manage list. |
| `CorporationBadge` / `AllianceBadge` | Entity logo + name; the default slot renders at every size. |
| `ContentViewer` + `ContentViewerLink` | Opening a page in a modal without leaving the one you are on. See below. |
| `FittingView` + `FittingViewLink` | Opening a fitting, or its skill plan, in a modal (a doctrine's ships, the Fleet Roles ship cards' View fitting and View skill plan). Its body is `FittingDetails`, which the fitting page uses too: the ring, who flies it, the skill plan, where to buy it and what changed. One `FittingView` per page; the link is a `Button` to the fitting page. |
| `SettingsLayout` + `SettingsGroup` + `SettingRow` + `SaveBar` | Every settings page. See below. |

### Pop-ups

Every pop-up is drawn by `Dialog` (so by `DialogButton`, `AlertDialog`, `ConfirmDialog` and `show_modal`) and looks the same: one title
size beside the X, a solid box, the page behind it dimmed (#4129; `src/styles/components/_dialog.scss`). A caller sets one thing, `width`:

| `width` | Desktop | For |
| --- | --- | --- |
| `small` | 512px | A question, a confirmation or a few fields |
| `medium` (default) | 704px | A form or some text |
| `large` | 960px | A table, steps or two columns |

A partial loaded into the site's modal says its width with `data-dialog-width` on its root element.

- Start the content with one heading: it becomes the title, wherever it is. Without a heading, pass `dialog_title`.
- End a form with `DialogActions`: the action on the right, in red, with a plain Cancel to its left. The action repeats the words that
  opened the pop-up ("Add moon" opens "Add moon"). A second, quieter action such as Reset goes in its `start` slot.
- A pop-up that only informs has no button on desktop, just the X.
- Don't set a pop-up's position, colour, title size or padding yourself. `testing/conventions` fails on the old props.

### Pop-ups on phones

Under 48rem every `Dialog` (so every `DialogButton`, alert, confirmation and `show_modal`) is a drawer from the bottom edge, with
its title and the X in a row that stays put (#3987; `docs/design/phone-drawers/`). `DialogActions` (or a
`manage-actions` row) puts the submit button at full width with Cancel under it. Don't position a dialog for phones yourself. A native `<dialog>` uses the `styles/mixins/_drawer.scss` mixins.

Give content that can be taller than the phone a wrapper with the class `dialog-foot` around its button: it stays in view while the
rest scrolls. `DialogButton`'s `bar` slot puts an action such as Clear beside the X, on phones only. Filters use both, with
`filter-sheet` on the content (`styles/components/_filter-sheet.scss`; #3981, `docs/design/phone-filters/`). `FilterLine` does all of
it for a list.

### Toasts

`Toast` is the one message that says an action is done ("3 invited", "AC Wolf copied"; #4198, #4243). `Viewport` renders it once: a page never
does. It stands at the bottom centre above the bottom bar, leaves after five seconds unless it is pointed at or has the focus, and starts
with a tick or up to three portraits (`helpers/toast.ts`). The rules and the message for every action on the site are in
`docs/design/toasts/`; the site moves to them area by area.

- **Words:** a few, in the past tense, naming the thing ("Pricing saved"). No full stop and no "successfully".
- From a partial: `Astro.response.headers.set('HX-Trigger', toast_trigger({ text }))`, or `return only_trigger(toast_trigger({ text }))` when
  nothing is swapped. Use the helper, as headers are ASCII only.
- From Alpine: `$dispatch('toast:show', { text })`.
- `tone: 'failed'` is red and stays until it is closed. Use it when there is no form left to say it in: what failed in a form is said in the
  form, and something that needs a decision is a dialog.
- **One next step:** a `link`, or an `action` button, never both. `action: { label, url, values, failed }` posts (Undo) and says `failed` when
  that doesn't work; the answer's own toast says what was done. `action: { label, run }` calls a function on the page (Try again).
- **Copying:** `ClipboardButton` with `copied_text`, or `copy_text(text, said)` on the page (`copy_expression` writes it for Alpine). A new copy
  takes the place of the last one (`key`), and the button's own words don't change.
- **It didn't work:** from a partial, `toast_trigger(failed_toast(t, "The fleet wasn't cancelled", error))`. It offers Try again, which sends the
  same request again; when the backend refused, it says why instead. Answer with the button as it was, or `only_trigger(...)`.
- **A form that saves in place** passes its `{ kind, message }` through `form_status(Astro.response.headers, status)`: saved goes in a toast, an error
  comes back for the form to show.
- **Saved twice:** the same words again take the place of the toast on screen. An autosave passes a `key`, so each save replaces the last.
- **Counting:** `counted(t, n, 'key_one', 'key')`.
- **Changing page:** send the toast, then open the page (`HX-Redirect`, `HX-Refresh`, `navigate()`). What is still on screen shows there, except
  what failed. A page that answers a form's POST with a redirect calls `toast_after_redirect(Astro.cookies, text)`.
- A dialog that opens closes the toasts that are done, so they never cover its buttons. One sent while a dialog is open stands over it, above
  the buttons of a phone drawer. A component that calls `showModal()` also dispatches `dialog:opened`.

### Page layouts

Every page uses one of five layouts (#4006; design in `docs/design/page-layouts/`). Pass `layout` to `PageLayout`
(`src/components/page/`), directly inside `Viewport`:

| `layout` | For | Second column (`aside`) |
| --- | --- | --- |
| `list` | Pick from many: fleets, orders, timers | |
| `item` | Everything about one thing: a fleet, an order, a fit | Optional |
| `form` | Fill in | The result as it is filled in |
| `guide` | Read | The contents |
| `menu` | Pick where to go: Market, Tools | |

They share one column (centred on wide screens; the path at the top starts on its edge), one header at one height and one space under the tabs, so a page sets no widths, margins or
padding of its own around its content. Settings pages have `SettingsLayout`; home, the corporation slideshow, the quiz and
the monthly reports keep their own, on `PageLanding`. Admin has its own frame (`AdminPage`), with the same title, column and edges.
Every other page uses `PageLayout`.

**The cover** (`cover`) is as wide as the page, dark behind the title and fading out below it. It drifts slowly from 991px up, and a
`video` (a loop in `public/videos/`) plays over `video_thumb`, or over `image`. Phones and pilots with reduced motion get the still
picture and never download the loop. Look at the tabs over a new, bright picture: text needs 4.5 to 1 on it.
`docs/design/visual-character/README.md` has the sizes.

Where everything goes, as `PageLayout` props and slots:

- **Title**, with an identifying picture before it when the page is about one thing (`media`: the ship, the character, the
  system's sun), then share and the page's help as a `?` (`help`, a `PageHelp`; `ButtonOrdersLearnMore` and
  `ButtonSRPLearnMore` take `help={true}`) attached to its end. No "Learn more" button.
  A corporation's Discord is its logo there too (`CorporationDiscordLink`), never a button.
- **Share** is drawn by `PageTitle` on every page people can share, so pages add no share or copy link button of their own;
  a page with its own `<h1>` puts a `PageShare` beside it. `src/helpers/share_pages.ts` says which pages those are and what a
  visit through a shared link is recorded as: a page in `sitemap.json` has the icon unless it says `"share": false` (pages
  only you can use, and forms; a tab has it when the other tabs of its page do, except Settings), and a page about one thing (a fit, a fleet) needs an entry in `ITEM_PAGES`, a
  `referrals.kind.*` label and, for its name in Account > Referrals, a kind in `backend/referrals/pages.py`.
- **One main action**, red and level with the title (`primary`, a `Button variant="primary"`), hidden when the pilot can't
  do it, with at most one grey button beside it (`secondary`), solid so the cover doesn't show through. No icons in either. A tab's own action goes here too, shown
  while that tab is open (`src/helpers/tab_button.ts`). A main button further down the page is `size="sm"` with the class
  `page-button`, which makes it as high (48px). Green is not a button colour. The same action on every row or card (Approve,
  Request a class) is grey, and its refusal is `tertiary`; the red one is in the dialog it opens.
- **Only sibling pages are tabs** (`tabs`), defined once per group in `src/helpers/page_tabs.ts` so every page of the group
  shows the same ones, and every tab keeps the section's title (Fleet History is titled "Fleets"). Nothing goes between the
  title and the tabs: when `SectionTabs` is in the page's content, a search, facts or a notice for every tab go inside it, before
  its panels.
- **Settings** is the tab with `icon: 'cog'`: the gear at the right end of the tabs, never inside More, shown only to those
  who can use it. A landing page without tabs (Our tribes) puts the gear beside its title. Your account keeps the word
  Settings.
- **The path at the top** starts with the section the menu lights (`src/helpers/neocom.ts`: an address outside its
  section's own, such as `/dscan/`, is listed there), uses page names, and ends with the open tab unless that is the first
  one (`src/helpers/page_path.ts`). `PageLayout` does this; a page passes `breadcrumbs` or `breadcrumb_page_title` only
  when its address doesn't say where it is. The home page, account, tasks, Admin, `/mcp/` and `/legal/` light no section.
- **Search, filters and sort** are one line above the list, drawn by `FilterLine` (`docs/design/search-and-filters/`): in the
  list's own component, or in the page's `toolbar` with the count at its right (`count`). A second set of filters is a menu,
  never a second row. View toggles have a line of their own.
- **An EVE time** is entered with `EveTimeInput` (a date box and a 24-hour clock box), or `FlatPicker` with `time_24hr`; a day alone with `FlatPicker` and `date_box()` (`@helpers/date_box`). The browser's own box follows the pilot's locale (month first, AM and PM); the `browser_time_box` conventions rule fails on it.
- **A form's button** goes after the last question: `PageFormButton`.
- **Everything else**, admin tools too, is a quiet link at the foot of the page (`foot`).

The page's button says the same as its form's: **Create** makes something new, **Add** records something that is already in
EVE, **Submit** means someone has to approve it, **Save** changes something.

### The bottom bar

`PageBar` is the only bar at the foot of the screen; don't pin another one there. On phones it is there whenever the page has
an action. On desktop it appears once the button beside the title has scrolled away. It says where you are (`bar_title`, when the title is
too long), at most one live fact (`fact` slot), then the buttons. A page with no action has no bar.

- `PageHeading` moves its own buttons into it, so a dialog button keeps its state and is never on the screen twice.
- `PageFormButton` puts a form's button there until the form's own is on the screen.
- `PageBarButton` (`src/components/blocks/`) does the same for a page's main button whose words change with what is picked
  ("Sell 500,000 LP" on Loyalty Points, "Order 2 ships" on Ship orders).
- Unfinished work takes it over until it is dealt with: `SaveBar` for unsaved changes, `SeedingPicksBar` for picked items. For
  another kind, send `page-bar:work` with `page_bar_members` (`src/helpers/page_bar.ts`). Work with more than two buttons sends
  `own: true` and teleports its content into `PAGE_BAR_WORK`, as the Members tab does for ticked pilots.
- A page's own strip that has to sit at the foot of a phone screen is pinned at 0 and adds `--bottom-bar-height`, which the bar
  keeps up to date, to its end padding (a sticky one takes it off its end margin too). Pinned above that height instead, the page
  shows in a gap under it. `testing/e2e/specs/pinned_strips.e2e.mjs` lists these strips.
- `Viewport`'s `bar_switcher` slot moves between pages like this one. It takes the place of the page's name and keeps the bar
  there at every width. A corporation's page has the corporations' logos in it, only when opened from Our corporations
  (`browsing_corporations_path`). The Ship Reimbursement tabs have `SrpSupportBar` there.
- The Deployment Update card (`DeploymentUpdate`, `docs/design/deployment-update/`) comes in above it, or above a strip the page
  pins there itself. It takes no room. It leaves after 10 seconds, and shows once a day, three times at most, until it is closed or
  opened. A new campaign needs its picture in `src/data/campaigns/deployment_art.ts`; without one the card has a plain sky.

### Settings pages

Settings follow one standard, the one GitHub, Discord and Linear use, so a corporation's settings, a campaign's and
the mentor program look and save the same way. The corporation, campaign, tribe group, fleet and account Settings tabs and the mentor pages are
built on it; a new settings surface starts from it rather than a stack of collapsible sections.

- **`SettingsLayout`**: the sections in groups on the left, one section on the right. Each item is a link
  (`?section=<id>`, so a section can be linked to); an item with `url` loads its partial into the content area
  with htmx and pushes the link. Mark only what needs doing: `flag` ("Not set", "Draft") or `count` (applications
  waiting). A surface with only a few settings (a mentor's own) is one page of groups without the list.
- **A section** is a partial: its `<h2>` (a status line beside it only when it says something the rows don't),
  then `SettingsGroup`s of `SettingRow`s, label on the left and the control on the right (`wide` for text fields).
  `SettingsGroup tone="danger"` is the red panel for actions that can't be undone, last in the section.
- **One save rule per form.** Text fields wait for Save: end the form with a `SaveBar`, which appears once a field
  changes and takes over the page's bottom bar (in a dialog, which covers that bar, it is a row of its own). A switch that posts on `change` applies at
  once and is marked `data-save-bar-ignore`. Errors show in the section and keep the bar up (`shown`).
- **Every settings screen is in Admin's list:** `backend/manage_hub/screens.py` and `src/json/manage_screens.json`. A save keeps the old
  value, so it can be undone ([settings-changes.md](architecture/settings-changes.md)).
- No captions explaining the UI: a row's description is for what the setting does, not how to use the page.

### Admin

Every settings screen for managers opens inside Admin (`/admin/`), reached from the gear at the foot of the sidebar or
Admin in the phone menu. A screen keeps its own address and gate; it renders in
`src/components/blocks/admin/AdminPage.astro` in place of `Viewport`:

```astro
<AdminPage screen="freight_routes" page_title={page_title} tabs={tabs} active_tab={section}>
    <Button slot="actions" variant="primary" size="sm">Add route</Button>
    ...
</AdminPage>
```

- **Adding a screen**: add it to both copies of the registry, `backend/manage_hub/screens.py` and
  `src/json/manage_screens.json`, in one of the ten areas, and render its page in `AdminPage`. The list, the gear and the
  phone menu follow from the pilot's gates (`src/helpers/admin.ts`). In `screens.py`, `team=False` lists a screen without
  making the people who open it a team that tasks can go to.
- Someone who opens any site screen sees the areas. A CEO or chief with nothing else sees their own corporation and tribe
  groups there, with their sections. The corporation and tribe group pages keep their Settings tab, and Admin shows the
  same sections.
- **Changes** (`/admin/changes/`) lists every save on these screens with its old and new value, and Undo. The save has to
  record it: [settings-changes.md](architecture/settings-changes.md).
- **To approve** (`/admin/approve/`) is first in the list, with a count, while something waits for this person: changes pilots
  asked an assistant for, each on its own page, and doctrine requests, which keep theirs. **Assistants**
  (`/admin/assistants/`, superusers) says which actions need approval: [assistant-actions.md](architecture/assistant-actions.md).
- **Find a setting** searches the settings by name and shows their value now, only on screens the person can open. A new
  setting is found once it has a line in `backend/manage_hub/find.py`; the screens are found by their name.
- No intro, role badge or "back" button: the list says where you are. The main action goes in the `actions` slot, red
  and 48px high as on every other page.

### Pages the ContentViewer can show

A page the `ContentViewer` can show is split in two: the page route renders its frame (`Viewport`, cover, hero,
SEO) around a **body component**, and the viewer's partial (`src/pages/partials/content_viewer_component.astro`)
renders the same body. Today that is posts, guides, the Warzone and Amamake Market reports, newsletters, Our values
and Our story. `src/helpers/content_viewer_sources.ts` lists every viewable page path, what each resolves to (title,
full page, width) and how wide the viewer opens.

- A `ContentViewerLink` to any viewable `href` opens it in the viewer; other hrefs stay plain links.
- Put `data-viewer-list` on the element around a set of links to let readers go through them without closing the viewer: on
  desktop an arrow on each side, and the arrow keys, open the previous or next link in page order. Phones have no arrows.
- Inside the viewer, a link to another viewable page (the next chapter, an older issue) opens in the viewer, and a
  section link (`#pilots`) scrolls the viewer.
- On phones a long body is tabs (`reports/PhoneReport.astro`) or closed rows (`data-fold`, `styles/components/_phone-fold.scss`), so
  it isn't one long scroll. `helpers/page_sections.ts` opens the tab or row a section link points at. `--phone-bleed` is how far a
  picture runs over the edge, `--phone-pinned-top` where a pinned title sits. See `docs/design/phone-page-previews/`.
- A body has no `<script>` (htmx swaps it in and would not run it) and no page frame or progress rail.
- To make a page viewable: give it a body component its route renders, add a source to `content_viewer_sources.ts`,
  and add the body to the partial's `BODIES`. `testing/helpers/content_viewer_sources.test.ts` checks each source's
  page and body.

## 4.2 Rust, the component library

Every shared component is in **Rust**, the Storybook at [my.minmatar.org/rust](https://my.minmatar.org/rust/) (source in `frontend/app/rust/`, linked from `/brand/`): live examples of each one with its props, the design tokens (generated from `src/styles/`), themes, fonts, icons and the SDE components. Look there before building something new.

- **Start from `frontend/app/rust/CATALOG.md`**: every shared component with its import, props, slots and stories, generated from the library (`testing/rust/catalog.test.ts`, `UPDATE_CATALOG=1` rewrites it). AI agents use it through the `rust-components` skill.
- A component that two features use belongs in `rust/library.ts` with a stories file in the same pull request. `testing/rust/library.test.ts` requires at least three stories, `play()` tests and a docs description for each.
- Adding a component to `rust/library.ts`, changing a component listed there or a composition, or changing a design token needs a person's justification in the pull request (the "Rust component library" section of `.github/pull_request_template.md`): why the existing library could not be used as is. `scripts/check_pull_request.py` fails the pull request without it, and an agent never writes it. A bug fix (no new component, prop, variant, token or look) needs no justification, only the bug-fix box and the bug under "Bug:".
- Feature blocks that render from props are under **Features** with typed fixture data (`rust/fixtures/features/`), one story per scenario, so a feature can be built and reviewed without the backend.
- **Covers** (guides, pages) use one of three skies, with one subject on the right and dark on the left. Foundations › Covers shows the rule and `testing/conventions/covers.test.ts` measures every cover (`docs/design/guide-covers/README.md`).
- Tokens as data: `/rust/tokens.json` (Design Tokens Community Group format), generated from `src/styles/` and kept current by `testing/rust/foundations.test.ts`.
- Stories are tests: `npm run test` renders every story and runs its `play()` (`testing/rust/stories.test.ts`), and CI runs them in Chromium against the production build.
- How it is organised (tokens → Layout → Components → EVE → Page → Features) and why: `frontend/app/rust/docs/Architecture.mdx`. How to write stories: `frontend/app/rust/docs/WritingStories.mdx`.

## 5. Component conventions

A component lives in `src/components/` (`blocks/`, `page/`, `partials/`, `compositions/`, `layout/`, `icons/`, `logos/`). One component per file.

Canonical skeleton:

```astro
---
import type { SomeType } from '@dtypes/layout_components'

interface Props {
    title:            string;
    size?:            number;
    [propName: string]: any;
}

const {
    title,
    size = 64,
    ...attributes
} = Astro.props;

delete attributes.class
---

<div class:list={['my-component', Astro.props.class]} {...attributes}>
    <slot />
</div>

<style lang="scss" define:vars={{ my_component_size: size }}>
    .my-component {
        width: var(--my_component_size);
    }
</style>
```

Conventions:

- `interface Props` with snake_case fields and defaults destructured from `Astro.props`; `[propName: string]: any` allows attribute passthrough.
- `delete attributes.class` so the caller's `class` is re-applied via `class:list={[...]}`, never overwritten.
- Bracket notation groups classes for readability: `class:list={['[ button ]', { narrow: narrow }, Astro.props.class]}`.
- `define:vars` maps props to **scoped** CSS custom properties (`lang="scss"`). Global/shared classes use `lang="scss" is:global` — reserve it for truly shared patterns.
- Which of two equally strong rules wins depends on the order a page loads them in: a component's CSS comes before the CSS of what uses it, and of two `<style>` blocks in one file the last one wins. `css_order.mjs` keeps the build in that order; don't rely on more than this, raise the specificity instead.
- Whitespace between two inline elements is a visible gap, except in a component whose template starts with an expression (`{rows.length > 0 && <div>…</div>}`), where it is dropped (`template_spacing.mjs`). Space inline items with `gap` or a margin, or write `{' '}`, rather than count on it.
- Tailwind is used for utility classes only; reference tokens via arbitrary values (e.g. `top-[var(--space-2xs)]`, `min-w-[100px]`, `text-highlight`). No `@apply` for whole components; no hand-rolled color/space literals.
- i18n: `import { i18n } from '@helpers/i18n'; const { t, translatePath } = i18n(Astro.url)`. User-visible strings go through `t(...)`; internal URLs through `translatePath(...)`. Keys built from data use `t(t_key('burst_kind_', kind))` (the prefix/suffix is type-checked against `ui.ts`) or, for a whole key from an API enum, `t(dynamic_key(state))`; never `t(x as any)`. Add a vitest that every value of a dynamic family has a key (see `testing/helpers/i18n_t_key.test.ts`). Exemption: editorial long-form content (the monthly reports in `components/blocks/warzone/` and `components/blocks/amamake-market/`, the guides in `components/blocks/*-guide/` and the ship-guide content in `src/data/*-guide/guide.ts`, and campaign write-ups in `components/blocks/campaigns/<campaign>/`) may keep its prose inline; page chrome around it (titles, buttons, labels, meta) still goes through `t()`.
- Shared UI types (colors, sizes, spaces) come from `@dtypes/layout_components` (`ButtonColors`, `ButtonSizes`, `TagColors`, `spaces`, `FlexInlineJustify`, `PageCoverOptions`, ...).
- Alpine directives (`x-data`, `x-on`, `x-show`, `x-collapse`, `x-trap`, `x-bind`) are for local UI state only — see rule 1.
- htmx attributes (`hx-*`) for anything that reads/writes server state.
- Loading, empty and error states:
  - Loading: a `*Skeleton` component that keeps the real layout and takes its fill from `@include skeleton.shimmer` / `skeleton.pulse` (see §6 Motion).
  - Empty: `<EmptyState title={t('x.empty')} />` renders one muted line (`--faded`, `--step--1`). For a panel whose whole body is empty, pass `hint` (or `prominent`) for a highlighted title with a hint, and an optional `action` slot. A whole page or tab with nothing in it takes a `picture` slot, `<img slot="picture" {...sneak_picture('clock')} />` (`@helpers/sneak`): the picture sits beside the text, above it on phones, and the title takes the heading font. The block has no padding of its own; the page's layout spaces it. Pick the pose by what is missing, and hide what has nothing to work on (the count, search, filters, stat tiles). Don't repeat the header's button in it. A search with no match uses the `capacitor` pose, names the search and offers "Clear search". Its styles live in `src/styles/components/_empty-state.scss`, loaded on every page, because htmx drops a partial's own `<style>` blocks. Don't style new `__empty` classes (the `bespoke_empty_state` ratchet).
  - Error: a partial that fetches from the API catches the failure and renders `<ErrorRefetch args={{ partial: PARTIAL_URL, error, delay }} />` (retry with backoff). Form/mutation partials keep inline errors (`InputError`) and say so with a `no-error-refetch: <reason>` comment (the `partial_error_state` ratchet).
- Access gates (pages, partials, nav, tiles, buttons) use `can(await get_gates(Astro), '<gate>')` from `@helpers/gates`; gates live in `src/json/feature_gates.json` and map to pilot features (see `docs/auth/frontend-feature-gating.md`). Never check Django permission strings or the JWT `is_superuser` claim for access. Per-object rights come from the resource API (`can_manage`, ...). A polled partial may start its data fetch before it awaits the gates (`start_early` from `@helpers/early_fetch`), as long as nothing is rendered until the gate passes; see "Partials that fetch data" in that doc.
- Session: `const { auth_token, user } = get_request_user(Astro)` from `@helpers/request_user` (decoded once per request; never read the `auth_token` cookie or import `jose` yourself). Pages and partials that need a login `return login_redirect(Astro)`; login links use `login_url(Astro)` (both in `@helpers/http_responses`). `testing/helpers/request_user.test.ts` enforces this.

## 6. Accessibility & behavior

- Dark-only theme: `color-scheme: dark`; body foreground/background from tokens (`--foreground` / `--background`).
- Color-blind mode: detect nothing manually — class `body.color-blind-mode` swaps the tokens automatically.
- Focus: keep default `:focus-visible` outlines (double outline on links, `outline: none` only when an explicit visible alternative exists, e.g. buttons scale on focus).
- `SkipToContent` exists; main content is `id="content"`.
- `.visually-hidden` for screen-reader-only text.
- Interaction media queries:
  - `@media (hover: hover)`: hover/focus scale effects (e.g. buttons `transform: scale(1.05)`). Any `:hover` rule that sets `transform`/`scale`/`translate`/`rotate` goes inside it, or a tap on a touch screen leaves the element stuck mid-effect. Keep a `:focus-visible` variant outside the query so keyboard users still get it (the `hover_motion_ungated` conventions rule enforces this).
  - `@media (hover: none)`: tactile press states (`scale(0.95)` on active).
- Dialogs/modals: focus-trap with `x-trap`, `aria-hidden` while closed, `inert` binding, Escape to close.
- Motion: looping animations stop under `@media (prefers-reduced-motion: reduce)`. Loading skeletons keep their layout in the component and take fill and motion from `@include skeleton.shimmer` / `skeleton.pulse` (`@use '<relative path>/styles/mixins/skeleton'`), which already do this; don't add per-component skeleton keyframes (the `skeleton_keyframes` ratchet fails on them).

### Content-Security-Policy

The middleware adds `Content-Security-Policy-Report-Only` to every page (`src/helpers/csp.ts`). Browsers block nothing yet; they post what the policy would block to `/api/csp-report`, which logs one line per kind of violation an hour (`CSP report-only: <directive> would block <address> on <page>`). A new third-party script, frame or API host goes into the lists in `csp.ts` in the same pull request. Once the reports are quiet the header switches to enforcing; later steps are nonces for inline scripts and Alpine's CSP build, which drop `'unsafe-inline'` and `'unsafe-eval'`. The e2e test `csp.e2e.mjs` checks the header, and every e2e test fails when its page posts a report (`testing/e2e/harness.mjs`).

## 6.1 Usability

The words and flows pilots meet (#3224). Longer reference content (doctrine guides, campaign write-ups) stays, one link away. Before sharing a design, run the checklist in [design/design-process-learnings.md](design/design-process-learnings.md): it holds what reviewers keep asking for.

| Element | Budget |
| --- | --- |
| Page lead (`*.leading_text`) | 15 words, one sentence: what you can do here |
| Section or field hint | 12 words |
| Button | 1–4 words, a verb naming the result |
| Confirmation text | 20 words: target, what changes, the amount if any |
| Error | 20 words: what happened, then what to do |
| Empty state | 6 words plus one action |

- **Plain words first:** pilot words before ESI or schema words ("Log in with EVE again", not "Fix ESI token").
- **One primary action per view.** It never rotates, times out or depends on hover. Destructive actions never share the primary's colour. `Button` takes `variant`: `primary` for that one action, `secondary` (the default) for the rest, `tertiary` for text-like actions such as Cancel, and `danger` for anything that deletes or removes. The legacy `color` and `outline` props still work (`outline` is `secondary`, `transparent` is `tertiary`, any other colour keeps its fill); new code uses `variant`.
- **Consequences before commit:** anything that moves ISK, roles, access or data names the target and amount. Prefer prevention, then undo, then a specific confirmation; never the browser's `hx-confirm` or a bare Yes/No. A destructive action uses `DestructiveConfirm` (or `show_destructive_confirm` / `destructive_confirm_attributes`): it requires `action_label`, `target` and `consequence`, takes `amount`, `affected_count` and `type_to_confirm`, and its accept button is the danger fill. Anything else uses `ConfirmDialog` through `show_confirm_dialog` or `confirm_attributes` (for htmx), which require `title`, `accept_label` and `cancel_label`: verbs, never Yes/No.
- **Never ask for what we know:** fields ESI, Discord or the account can answer are pre-filled or removed. Validate on blur, not on submit.
- **Times show local, EVE and countdown together.**
- **Deep links orient:** a page opened from a Discord ping says what it is, which pilot you act as, and what you can do.
- **Synced data shows its age:** anything read from ESI shows when it last updated.

`native_confirm` (`hx-confirm=`) in `testing/conventions/rules.ts` is absolute: no file may use it. The `multiple_primary_buttons` rule fails a page, partial or component with more than one `variant="primary"` Button. Ratchets: `unused_i18n_key` (a `ui.ts` key nothing references), `vague_error_copy` ("An error occurred"), `proceed_copy` ("Proceed"), `are_you_sure_copy`, `happy_talk` ("Welcome", "Please note", "In order to") and `long_lead` (a lead over 15 words).

## 7. Verification

Run from `frontend/app/`:

```bash
npm run check      # astro check ratchet: fails when a file has more type errors than testing/conventions/type_check_baseline.json allows
npm run test       # vitest
```

Do not merge frontend changes that fail `npm run check`.


## Dates, times and ISK

One way each, from `@helpers/date`, `@helpers/numbers` and, in an Alpine `x-data`, the browser sources in
`@helpers/local_time` and `SHORT_ISK_TEXT`. Never a `toLocaleDateString` or `toFixed` of your own
(the `inline_date` conventions rule fails on a day or a clock).

| Where | Looks like | Helper |
| --- | --- | --- |
| A day in a list, a card or a sentence | Thu 24 Dec | `eve_day_short` |
| The same in another year | 24 Dec 2025 | `eve_day_short` |
| The last day of an agreement, months away | 1 Jul | `agreement_day` |
| A day in a page title or a report | 24 December 2026 | `eve_day_long` |
| A time | 19:00 EVE | `eve_time_text` |
| A day and its time | Thu 24 Dec, 19:00 EVE | `format_date_time` |
| The pilot's own time | 14:00 your time, Thu 20:30 your time | `LocalTime`: `--fleet-yellow` at every hour |
| ISK in a list, a card or a report | 14B ISK, 95.6B ISK, 700M ISK | `format_isk` |
| ISK someone pays, and tooltips | 700,000,000 ISK | `format_isk_full` |
| LP, units, m³ in short | 12.4M | `format_compact` |

- Short amounts have three figures and no trailing zeros. A difference has its sign (`SHORT_AMOUNT_SIGNED`).
- The amount carries its ISK. Leave it out (`unit: false`) only where a column heading, a chart's label or the second
  half of a pair right beside it says ISK.
- A test or story that names a day of this year freezes the clock, or builds the text with the helper: the year appears
  once the year changes.

## One word for each thing

Use the same word everywhere, in `i18n/ui.ts`, guides and Discord messages. `testing/helpers/one_word.test.ts` fails on
the old ones.

| Meaning | Write |
| --- | --- |
| Get in | Sign in; "Log in with EVE" when the button opens EVE's login |
| Leave | Sign out |
| Renew EVE access | Log in with EVE again |
| Main character | Main |
| Our clock | EVE time, not UTC |
| Training lists | Skill plans |
| Fight log | Combat log |
| Losses paid back | Ship Reimbursement in titles, SRP in text |
| The pilot's own things | Your, not My, unless the pilot is speaking ("I've got my minerals") |
| EVE year | YC128, no space |
