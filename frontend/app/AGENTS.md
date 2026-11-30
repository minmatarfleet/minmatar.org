# Frontend AI rules

Full methodology: **`../../docs/frontend-design.md`** (read it before editing UI). Non-negotiable rules:

## Component library first (Rust)
- **Before writing markup or CSS, read `rust/CATALOG.md`**: every shared component with its import, props, slots and stories (Rust, the Storybook at my.minmatar.org/rust). Use the stories file as the usage example. Skill: `.claude/skills/rust-components/SKILL.md`.
- Prefer: use a component as is → add a prop (and a story) → compose → only then write a new one.
- A shared component goes in `rust/library.ts` with a stories file (≥3 stories, `play()` tests, docs description). A feature block that renders from props gets a `Features` story with typed fixtures (`rust/fixtures/features/`). Regenerate the catalog: `UPDATE_CATALOG=1 npx vitest run testing/rust/catalog.test.ts`.
- Tokens: `rust/public/tokens.json` / `src/styles/properties/`. Images: `rust/foundations/imagery_collections.ts`.

## Interactivity & state
- **htmx owns all server state.** Data fetching, mutations, partial re-renders, DOM updates → htmx (`hx-*`, `hx-swap-oob`) against partials in `src/pages/partials/*_component.astro`. Server renders HTML; never build DOM from JSON.
- **Alpine = minor, local UI only**: toggles, collapsibles, filters, dialog open/close.
- **Never** use Alpine to call endpoints (`fetch()`/axios) or hold/drive DOM from server data. If data must change the DOM, use an htmx partial.
- Swapped-in partials are initialised globally (`src/helpers/swap_init.ts`). Never `htmx.process()` swapped content (an `hx-trigger="load"` element would fetch twice) and don't add `htmx:afterSwap` re-init scripts; `htmx.process()` is only for markup Alpine creates (`x-teleport`, `x-if`/`x-for`). Load deferred slots with `LazyPartial`.

## Naming
- **snake_case** for props, variables, functions, files. **PascalCase** for interfaces and data types only.

## Styling
- Never hardcode colors/spacing/type — use the CSS custom properties in `src/styles/properties/` (`--fleet-red`, `--space-*`, `--step-*`, fonts, transitions). No raw px/rem for spacing/type, no hand-rolled hex.
- Z-index only via the layered chain in `_z-index.scss`. Transparency via the `.*-transparency` effect classes.
- Compose layout from `src/components/compositions/` (`Wrapper`, `Grid`, `FlexInline`, `Flexblock`, `FixedFluid`, `BlockList`, `XFadeScroll` for horizontal scroll, …) rather than hand-rolling.
- Reuse `Button`, `Badge`, `Tag`, `Input`, and `ComponentBlock` for bordered panels (`Card` is only the hover picture card); one `.astro` component per file; scoped `<style lang="scss">` (`is:global` only for shared classes); `define:vars` to pass props into CSS.

## Accessibility
- Dark-only; respect `body.color-blind-mode`; keep `:focus-visible`; gate hover effects behind `@media (hover: hover)` and tactile press behind `@media (hover: none)`.

## Usability

Word budgets, one fixed primary action, consequences named before commit (site `ConfirmDialog`, never `hx-confirm`), no "An error occurred" / "Proceed" / "Are you sure" / "Welcome" copy, no unused `ui.ts` keys: see `docs/frontend-design.md`, "Usability". The conventions ratchets enforce them.

## Verify
From this directory: `npm run check` and `npm run test` (which includes every Rust story as a test). Don't finish until `npm run check` passes. Look at UI changes in Storybook with `npm run rust`.

## Reviews

Before a pull request, run both on the final diff and paste their results into the template: `frontend-review`
(`.claude/skills/frontend-review/SKILL.md`, how it's built) and `usability-review`
(`.claude/skills/usability-review/SKILL.md`, whether it's easy to use; required when `src/` changes).
