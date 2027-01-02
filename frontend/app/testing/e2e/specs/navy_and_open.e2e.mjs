// Navy and Open (#4255): a doctrine with a Navy variant on its page, in its
// editor and on a fleet, with the seeded Warzone Phoons (seed_navy_and_open: Navy at
// the home staging, Open at Assah). The fleet it schedules stays on
// Fleet Schedule, so this runs after fleet_schedule.e2e.mjs, which counts them.

import { assert, test } from '../harness.mjs'

const SDE = { needs_sde: true }

const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/${name}.png` })
}

const open_doctrine = async (visit, path, as = 'member', width = 'desktop', doctrine = 'Warzone Phoons') => {
    const { page } = await visit(as, '/ships/doctrines/?tab=home', { width, expect_status: 200 })
    const href = await page.locator('.doctrine-tile', { hasText: doctrine }).getByRole('link').first().getAttribute('href')
    const id = href.match(/doctrines\/(\d+)/)[1]
    return (await visit(as, path(id), { width, expect_status: 200 })).page
}

const fits_page = (page) => page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)

for (const width of ['desktop', 'phone']) {
    test(`a doctrine opens on the home staging's variant, and the toggle shows the other @${width}`, async ({ visit }) => {
        const page = await open_doctrine(visit, (id) => `/ships/doctrines/${id}/`, 'member', width)
        const ship = (name) => page.locator('.doctrine-ship').filter({ hasText: name })
        const toggle = page.getByRole('group', { name: 'Variant' })
        await toggle.waitFor()
        assert.ok(await ship('Augoror').count(), 'Navy has Tech 1 logistics')
        assert.equal(await ship('Guardian').count(), 0)
        assert.ok(await fits_page(page), 'the page scrolls sideways')
        await shot(page, `doctrine-navy-${width}`)

        await toggle.getByRole('link', { name: 'Open' }).click()
        await ship('Guardian').first().waitFor({ state: 'attached' })
        assert.equal(await ship('Augoror').count(), 0)
        assert.match(page.url(), /variant=open/)
        await page.reload()
        await ship('Guardian').first().waitFor({ state: 'attached' })
        await shot(page, `doctrine-open-${width}`)
    }, SDE)

    test(`the editor shows a default for each staging once the switch is on @${width}`, async ({ visit }) => {
        const page = await open_doctrine(visit, (id) => `/ships/doctrines/edit/${id}/`, 'admin', width)
        const navy_variant = page.getByRole('checkbox', { name: 'Navy variant' })
        const defaults = page.locator('#doctrine-variants')
        await defaults.waitFor()
        assert.equal(await navy_variant.isChecked(), true)
        assert.equal(await defaults.getByRole('radiogroup').count(), 2)
        assert.equal(await defaults.getByRole('radiogroup').first().getByRole('radio', { name: 'Navy' }).isChecked(), true)
        assert.ok(await fits_page(page), 'the page scrolls sideways')
        await defaults.scrollIntoViewIfNeeded()
        await shot(page, `editor-${width}`)
        await page.getByText('Navy variant', { exact: true }).click()
        await defaults.waitFor({ state: 'hidden' })
    }, SDE)

    test(`the editor changes one variant's ships and leaves the other's @${width}`, async ({ visit }) => {
        const page = await open_doctrine(visit, (id) => `/ships/doctrines/edit/${id}/`, 'admin', width)
        const row = (name) => page.locator('.doctrine-row').filter({ hasText: name })
        const ships = page.getByRole('radiogroup', { name: 'Variant', exact: true })
        const show = (name) => ships.getByText(name, { exact: true }).click()
        const count = async () => parseInt((await page.getByRole('heading', { name: /^Ships/ }).innerText()).match(/\d+/)[0])
        const bar = page.locator('.doctrine-bar')
        await row('Augoror').waitFor()
        assert.equal(await row('Guardian').count(), 0, 'Navy is shown first')
        assert.equal(await count(), 5)
        await ships.scrollIntoViewIfNeeded()
        await shot(page, `editor-navy-${width}`)

        // A hull a Navy gate refuses can't be added while Navy is shown.
        const search = page.locator('#doctrine-add-fit')
        const result = (name) => page.locator('#doctrine-add-results li').filter({ hasText: name }).filter({ visible: true })
        await search.fill('guardian')
        assert.equal(await result('Guardian').count(), 0)
        await page.getByRole('heading', { name: /^Ships/ }).click()
        await row('Maller').getByRole('button', { name: /^Remove/ }).click()
        await row('Maller').getByText('Removed', { exact: true }).waitFor()
        assert.match(await bar.innerText(), /: 1\b/)

        await show('Open')
        await row('Guardian').waitFor()
        assert.equal(await count(), 7)
        assert.equal(await row('Augoror').count(), 0)
        await row('Maller').getByRole('button', { name: /^Remove/ }).waitFor()
        await search.fill('guardian')
        await result('Guardian').first().waitFor()
        await page.getByRole('heading', { name: /^Ships/ }).click()
        assert.ok(await fits_page(page), 'the page scrolls sideways')
        await shot(page, `editor-open-${width}`)

        const review = page.locator('#doctrine-review')
        await bar.getByRole('button', { name: 'Review and send' }).click()
        await review.locator('.doctrine-review__row').first().waitFor()
        assert.deepEqual(await review.locator('.doctrine-review__what').allInnerTexts(), ['Navy: Removed from Utility'])
        await review.getByRole('button', { name: 'Keep editing' }).click()
        await bar.getByRole('button', { name: 'Discard' }).click()

        // Off: the doctrine keeps its Open ships, and the review says what goes.
        await page.getByText('Navy variant', { exact: true }).click()
        await ships.waitFor({ state: 'hidden' })
        assert.equal(await count(), 7)
        await bar.getByRole('button', { name: 'Review and send' }).click()
        await review.getByText('Navy variant').waitFor()
        assert.equal(await review.locator('.doctrine-review__row').count(), 6)
        assert.match(await bar.innerText(), /: 6\b/)
        await shot(page, `editor-off-${width}`)
    }, SDE)

    test(`turning Navy on copies the ships a Navy gate lets in @${width}`, async ({ visit }) => {
        const page = await open_doctrine(visit, (id) => `/ships/doctrines/edit/${id}/`, 'admin', width, 'Typhoons')
        const rows = (name) => page.locator('.doctrine-row').filter({ hasText: name })
        const count = async () => parseInt((await page.getByRole('heading', { name: /^Ships/ }).innerText()).match(/\d+/)[0])
        const ships = page.getByRole('radiogroup', { name: 'Variant', exact: true })
        const before = await count()
        assert.equal(await ships.isVisible(), false)
        await page.locator('#doctrine-add-fit').fill('guardian')
        await page.locator('#doctrine-add-results').getByRole('option', { name: /Guardian/ }).first().click()
        await page.getByRole('heading', { name: /^Ships/ }).click()
        await rows('Guardian').waitFor()

        await page.getByText('Navy variant', { exact: true }).click()
        await ships.waitFor()
        await rows('Guardian').waitFor({ state: 'detached' })
        assert.equal(await count(), before)
        // What it starts with isn't marked as new.
        assert.equal(await page.getByText('New', { exact: true }).filter({ visible: true }).count(), 0)
        await ships.getByText('Open', { exact: true }).click()
        await rows('Guardian').waitFor()
        assert.equal(await count(), before + 1)

        await page.locator('.doctrine-bar').getByRole('button', { name: 'Review and send' }).click()
        const review = page.locator('#doctrine-review')
        await review.getByText('Open: Added to Core').waitFor()
        assert.equal(await review.getByText(/^Navy: Added to/).count(), before)
        const changes = (await page.locator('.doctrine-bar').innerText()).match(/: (\d+)/)[1]
        assert.equal(await review.locator('.doctrine-review__row').count(), Number(changes))
    }, SDE)

    test(`a proposed doctrine starts its Navy ships from the ones picked @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/ships/doctrines/propose/', { width, expect_status: 200 })
        const toggle = page.getByRole('radiogroup', { name: 'Variant' })
        assert.equal(await toggle.isVisible(), false)
        await page.locator('#role-primary').selectOption([{ label: '[FL33T] Augoror' }, { label: '[FL33T] Guardian' }])
        await page.getByText('Navy variant', { exact: true }).click()
        await toggle.getByText('Navy', { exact: true }).click()
        const navy = page.locator('#navy-role-primary')
        await navy.waitFor()
        const picked = () => navy.evaluate((select) => [...select.selectedOptions].map((option) => option.text))
        assert.deepEqual(await picked(), ['[FL33T] Augoror'])
        assert.equal(await navy.locator('option', { hasText: 'Guardian' }).count(), 0)
        assert.ok(await fits_page(page), 'the page scrolls sideways')
        await shot(page, `propose-${width}`)
        await page.locator('[name="name"]').fill('Proposed Phoons')
        const sent = page.waitForRequest(/doctrine_proposal_form_component/)
        await page.getByRole('button', { name: 'Show changes' }).click()
        const form = new URLSearchParams((await sent).postData())
        assert.equal(form.getAll('primary').length, 2)
        assert.equal(form.getAll('navy_primary').length, 1)
        await page.locator('#doctrine-proposal-result').getByText('Changes against the current version').waitFor()
    }, SDE)

    test(`a fleet keeps its variant, and switching asks the pilots it drops to pick again @${width}`, async ({ visit, allow }) => {
        // Two parts of the form that follow the location update at once.
        allow('Transition was skipped')
        // No portraits without a network.
        allow('tsParticles - Error loading image')
        const { page } = await visit('admin', '/fleets/add/', { width, expect_status: 200 })
        const variant = page.getByRole('radiogroup', { name: 'Variant' })
        const starts_on = (value) => page.waitForFunction((value) => document.querySelector(`[name="doctrine_variant"][value="${value}"]`).checked, value)
        const choose = (name) => variant.getByText(name, { exact: true }).click()
        assert.equal(await variant.isVisible(), false)

        const doctrine = page.locator('select[name="doctrine_id"]')
        const location = page.locator('select[name="location_id"]')
        const home = await location.inputValue()
        const forward = await location.locator('option', { hasText: 'Assah' }).getAttribute('value')
        // The page's cover follows the location: wait for it before moving again.
        const move_to = async (value) => {
            const cover = page.waitForResponse(/partials\/fleet_cover/)
            await location.selectOption(value)
            await (await cover).finished()
            await page.waitForTimeout(500)
        }
        await doctrine.selectOption({ label: 'Warzone Phoons' })
        await variant.waitFor()
        await starts_on('navy')
        await move_to(forward)
        await starts_on('open')
        await choose('Navy')
        await move_to(home)
        await move_to(forward)
        // The FC's own pick stays when the fleet moves.
        await starts_on('navy')
        await variant.scrollIntoViewIfNeeded()
        await shot(page, `schedule-${width}`)

        await page.locator('[name="objective"]').fill('Variant test')
        await page.locator('textarea[name="description"]').fill('Variant test')
        const audience = page.locator('select[name="audience_id"]')
        if (await audience.count()) await audience.selectOption({ index: 1 })
        await page.getByRole('button', { name: 'Schedule fleet' }).filter({ visible: true }).first().click()
        await page.waitForURL(/fleets\/upcoming\/\d+/)
        const path = new URL(page.url()).pathname

        // The pilot comes as Tech 1 logistics, which Open leaves out.
        const pilot = (await visit('member', path, { width, expect_status: 200 })).page
        const button = (on, name) => on.getByRole('button', { name, exact: true }).filter({ visible: true }).first()
        assert.match(await pilot.locator('#fleet-variant').innerText(), /navy/i)
        await shot(pilot, `fleet-navy-${width}`)
        await button(pilot, "I'm coming").click()
        await pilot.locator('#fleet-coming').getByRole('heading', { name: "You're coming" }).waitFor()
        await button(pilot, 'Change ship').click()
        const flying = pilot.locator('.fleet-flying')
        await flying.waitFor()
        assert.equal(await flying.getByText('Guardian').count(), 0, 'only the variant\'s ships are offered')
        await flying.getByText('Augoror').first().click()
        await flying.getByRole('button', { name: 'Save' }).click()
        await pilot.locator('#fleet-coming', { hasText: 'Augoror' }).waitFor()

        await page.goto(`${new URL(page.url()).origin}${path}#overview`)
        await button(page, 'Change ships').click()
        const bring = page.locator('.fleet-wanted')
        await bring.getByRole('radiogroup', { name: 'Variant' }).getByText('Open', { exact: true }).click()
        await bring.getByText('1 Augoror pilot has to pick again.').waitFor()
        await shot(page, `bring-${width}`)
        await bring.getByRole('button', { name: 'Save' }).click()
        await page.locator('#fleet-variant', { hasText: /open/i }).waitFor()

        await pilot.reload()
        const card = pilot.locator('#fleet-coming')
        await card.getByRole('heading', { name: 'Pick another ship' }).waitFor()
        await card.getByText('This fleet switched to Open.').waitFor()
        assert.ok(await fits_page(pilot), 'the page scrolls sideways')
        await card.scrollIntoViewIfNeeded()
        await shot(pilot, `pick-again-${width}`)
        await button(pilot, 'Change ship').click()
        await flying.getByText('Guardian').first().click()
        await flying.getByRole('button', { name: 'Save' }).click()
        await card.getByRole('heading', { name: "You're coming" }).waitFor()
        assert.match(await card.innerText(), /Guardian/)
    }, SDE)
}
