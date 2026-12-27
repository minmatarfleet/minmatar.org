---
paths:
  - "frontend/app/**"
---

# Frontend design & methodology

Read **`docs/frontend-design.md`** — it is the source of truth. The rules below are the non-negotiables.

## 1. Interactivity & state management

- **htmx owns all server state.** Any data fetching, mutation, partial re-render, or DOM update that reflects server state must use htmx (`hx-get`/`hx-post`/`hx-swap`/`hx-swap-oob`) against server-rendered partials in `src/pages/partials/*_component.astro`. The server renders HTML; the client never builds DOM from JSON.
- **Alpine.js is for minor, local UI interactivity only**: toggles, collapsibles, filters over already-rendered DOM, dialog open/close, small transient UI state.
- **Forbidden**: Alpine calling endpoints (`fetch()`/axios), holding server data in Alpine state, or driving DOM updates from fetched data. If data must update the DOM, use an htmx partial.
- Swapped-in partials are initialised globally by `src/helpers/swap_init.ts` (htmx processes what it swaps; `Alpine.initTree` and tooltips run on the swap target). Don't add `htmx:afterSwap` re-init scripts and don't call `htmx.process()` on swapped content: re-processing an `hx-trigger="load"` element fires its request twice. Call `htmx.process()` only on markup Alpine creates itself (`x-teleport`, `x-if`/`x-for`), as `DialogButton` and `Dropdown` do. Load deferred slots with `LazyPartial`.
- Do **not** add new Alpine `fetch()` callers. Existing ones (e.g. `LoyaltyOrderBook`, `PageProgressTracker`) are pending migration; those that act as the pilot call the same-origin `/api/session/<path>` route, which adds the session token server-side. Never render `auth_token` into markup or client config: pass a `signed_in` boolean (`testing/conventions/session_token_markup.test.ts`).

## 2. Naming

- **snake_case** for props, variables, functions, files, and CSS custom properties.
- **PascalCase** for TypeScript interfaces and data types/type aliases (`PageCoverOptions`, `ButtonColors`).
- Legacy camelCase props exist; do not copy them into new code.

## 3. Design tokens — never hardcode values

- Use the CSS custom properties in `src/styles/properties/`: colors (`--fleet-red`, `--fleet-yellow`, `--alliance-blue`, `--militia-purple`, `--green`, semantic `--foreground`/`--highlight`/`--background`), Utopia fluid space `--space-*` and type `--step-*`, fonts (`--heading-font`/`--button-font`/`--default-font`), layout widths, transitions (`--fast-transition`…`--slowest-transition`).
- No raw `px`/`rem` for spacing/type; no hardcoded hex colors or white/black `rgba()` tints. Use the alpha tokens (`--border-color`, `--border-color-hover`, `--faded`, `--surface-sunken`; `--hairline*` and `--text-muted` are retired) or `color-mix(in srgb, var(--token) N%, transparent)` for other alphas. For glass/transparency use the `.*-transparency` effect classes.
- Z-index must derive from the layered chain in `_z-index.scss` (`--header` → `--neocom` → `--backdrop` → `--dialog` → `--page-finder` → `--alert` → `--dialog-close` → `--tooltips`). Never invent z-index values.

## 4. Layout

- Compose from `src/components/compositions/` (`Wrapper`, `Grid`, `FlexInline`, `FlexInlineSiblings`, `Flexblock`, `FixedFluid`, `FluidFixed`, `BlockList`, `XFadeScroll`) instead of hand-rolling flex/grid. Wide tables and chip rows scroll inside `XFadeScroll`, not a hand-rolled `overflow-x: auto`.
- Pass spacing via tokens. Reuse `Button`, `Badge`, `Tag`, `Input` rather than restyling raw elements. Pick a `Button`'s `variant` by what it does: one `primary` per page or partial, `danger` for destructive actions, `tertiary` for text-like ones, otherwise the default `secondary`. Don't use `color` for emphasis in new code. A bordered panel is `ComponentBlock`; `Card` is only the picture card with hover actions.
- Pages use one of the five layouts of `PageLayout` (`docs/frontend-design.md`, "Page layouts"). There is one bottom bar, `PageBar`: never pin another strip to the foot of the screen.
- Settings pages use the settings standard (`docs/frontend-design.md`, "Settings pages"): `SettingsLayout` for the section list, `SettingsGroup` + `SettingRow` for the rows, `SaveBar` to save a form of text fields. Not stacks of collapsible sections.

## 4.1 Rust (the component library) — look here first

- **Before writing UI, read `frontend/app/rust/CATALOG.md`** (every shared component: import, props, slots, stories) and use the component's stories file as the usage example. Full workflow: the `rust-components` skill (`.claude/skills/rust-components/SKILL.md`). Rust is deployed at `/rust`.
- Order of preference: use a component as is → add a prop to it (with a story) → compose → write a new one.
- A component used by a second feature goes into `rust/library.ts` with a stories file (≥3 stories, `play()` tests, a docs description) in the same PR; `testing/rust/library.test.ts` enforces it. A feature block that renders from props gets a `Features/<Area>` story with typed fixtures in `rust/fixtures/features/`.
- After changing a library component or tokens, regenerate: `UPDATE_CATALOG=1 npx vitest run testing/rust/catalog.test.ts`, `UPDATE_TOKENS=1 npx vitest run testing/rust/foundations.test.ts` (both fail in CI when stale).
- Conventions: `frontend/app/rust/docs/WritingStories.mdx`. Run one folder's stories as tests with `RUST_STORY_FILTER=components/forms npx vitest run testing/rust`.

## 5. Component conventions

- One `.astro` component per file; `interface Props` with snake_case fields, defaults destructured from `Astro.props`, and `[propName: string]: any` for passthrough.
- `delete attributes.class` then re-apply the caller class via `class:list={[...]}`, using bracket groups (`class:list={['[ button ]', Astro.props.class]}`).
- Scoped `<style lang="scss">` by default; `is:global` only for shared classes. Pass props into CSS via `define:vars`.
- Tailwind = utilities only; reference tokens with arbitrary values (`top-[var(--space-2xs)]`). No component-level `@apply` blobs.
- User-visible strings via `@helpers/i18n` (`t`, `translatePath`); shared UI types via `@dtypes/layout_components`.
- Empty lists/panels render `<EmptyState title={t(...)} />` (add `hint` for a whole-panel empty); a partial that fetches from the API renders failures with `ErrorRefetch`. Both are styled globally, so they work inside htmx partials. No new `__empty` styles.
- Access gates (pages, partials, nav, tiles, buttons) use `can(await get_gates(Astro), '<gate>')` from `@helpers/gates`; gates live in `src/json/feature_gates.json` and map to pilot features (see `docs/auth/frontend-feature-gating.md`). Never check Django permission strings or the JWT `is_superuser` claim for access. Per-object rights come from the resource API (`can_manage`, ...).

## 5.1 Text and links pilots write

- Never `set:html` text a pilot wrote (Markdown, post bodies, a `?message=`) as it comes: render Markdown with `render_markdown()` or pass HTML through `sanitize_html()` (`@helpers/safe_html`). marked does not sanitize.
- A URL a pilot typed goes into `href` through `safe_href()` (http(s) or a site path, else no link); the backend schema checks it too (`app.links.is_safe_link`).
- A site path taken from the URL to redirect to (`?route=`, `?redirect=`, `?return=`) goes through `local_path()` (`@helpers/local_path`): a path on this site, or the fallback. Never pass one to `Astro.redirect`, `location.href` or `define:vars` as it comes. A full return URL (a sign-in or pilot round trip, `?redirect_url=`, a `redirect_after_*` cookie) goes through `site_return_path()` (`@helpers/site_return`), checked when stored and when read.
- Put server values into Alpine `x-data` with `JSON.stringify(value)`, never inside `'…'` or `` `…` `` in the expression.

## 6. Accessibility

- Dark-only theme; never fight `body.color-blind-mode` (it swaps `--fleet-red`/`--green`/`--button-color` automatically).
- Preserve `:focus-visible` outlines; `outline: none` only when an explicit visible alternative exists.
- Gate hover/focus scale effects behind `@media (hover: hover)` and tactile press states behind `@media (hover: none)`.
- Keep `SkipToContent` / `id="content"` and use `.visually-hidden` for screen-reader text.

## 6.1 Usability

- Word budgets (`docs/frontend-design.md`, "Usability"): a page lead is one sentence of at most 15 words; a hint 12; a button 1–4 words naming the result; a confirmation or error 20; an empty state 6 plus one action.
- One fixed primary action per view; destructive actions never share its colour.
- Consequences before commit: destructive actions use `DestructiveConfirm` (action, target, consequence; `type_to_confirm` for the irreversible ones); other confirmations use `ConfirmDialog` with verb `accept_label`/`cancel_label` (`confirm_attributes` for htmx). Never `hx-confirm` (the rule rejects it) or a bare Yes/No.
- Never ask for what ESI, Discord or the account knows; validate on blur.
- No "An error occurred", "Proceed", "Are you sure", "Welcome", "Please note" or "In order to" in `ui.ts`; delete keys nothing uses. The conventions ratchets enforce these.

## 7. Verify

Run from `frontend/app/`: `npm run check` (astro check ratchet: fails when a file has more type errors than `testing/conventions/type_check_baseline.json` allows) and `npm run test` before finishing. No frontend change merges with failing `npm run check`.
