// The timer board (docs/design/timers-page/) on Universe > Timers and in a campaign.
// Data: seed_timers in backend seed_e2e. One customs office is out now, ours is in
// three hours, a named Fortizar is tomorrow or the day after.

import { assert, test } from '../harness.mjs'

const UNIVERSE = '/universe/timers/'
const CAMPAIGN = '/campaigns/e2e-push/#timers'

const section = (page, name) => page.getByRole('region', { name })
const row = (page, place) => page.locator('[data-timer]').filter({ hasText: place })
const add_timer = (page) => page.getByRole('button', { name: 'Add timer', exact: true }).filter({ visible: true })
const fits = async (page) => {
    const [width, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth])
    assert.ok(width <= screen, `${page.url()} is ${width}px wide on a ${screen}px screen`)
}
// Pictures to look at, only when asked for: E2E_SHOTS=dir.
const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/${name}.png` })
}

for (const width of ['desktop', 'phone']) {
    test(`Universe > Timers: what is active on top, then the rest by day @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', UNIVERSE, { width, expect_status: 200 })
        const active = section(page, 'Active now')
        await active.getByText('Dital', { exact: true }).waitFor()
        assert.equal(await active.locator('[data-timer]').count(), 1)
        // How long a customs office stays open isn't confirmed, so it has no countdown.
        assert.equal((await active.locator('[data-count]').innerText()).trim(), 'Unknown')

        await row(page, 'Kourmonen').waitFor()
        assert.match(await row(page, 'Sosala V').innerText(), /Defend/)
        assert.doesNotMatch(await row(page, 'Dital').innerText(), /Defend/)
        assert.match(await row(page, 'Kourmonen').innerText(), /Gate Keep/)
        assert.equal(await row(page, 'Kamela').count(), 0, 'a repaired timer is still listed')
        assert.equal(await add_timer(page).count(), 1)
        await fits(page)
        await shot(page, `timers-universe-${width}`)

        await row(page, 'Dital').locator('summary').click()
        await row(page, 'Dital').getByRole('link', { name: 'Schedule fleet' }).waitFor()
        await row(page, 'Dital').getByRole('button', { name: 'Copy timer' }).waitFor()
        await fits(page)
        await shot(page, `timers-universe-open-${width}`)
    })

    test(`a campaign's Timers tab has its own timers and its own past ones @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', CAMPAIGN, { width, expect_status: 200 })
        await section(page, 'Active now').getByText('Dital', { exact: true }).waitFor()
        await row(page, 'Kourmonen').waitFor()
        assert.equal(await row(page, 'Huola III').count(), 0, "another campaign's timer is listed")
        assert.equal(await add_timer(page).count(), 1)
        await fits(page)
        await shot(page, `timers-campaign-${width}`)

        await page.getByRole('button', { name: 'Past timers' }).click()
        await page.getByText('Kamela').filter({ visible: true }).first().waitFor()
        assert.equal(await page.getByText('Huola').filter({ visible: true }).count(), 0)
        await shot(page, `timers-campaign-past-${width}`)
    })
}

test('a link to one timer opens its row', async ({ visit }) => {
    const { page } = await visit('admin', UNIVERSE, { expect_status: 200 })
    await row(page, 'Huola III').waitFor()
    const id = await row(page, 'Huola III').getAttribute('id')
    await page.goto(new URL(`/universe/timers/#${id}`, page.url()).href)
    await page.reload()
    await page.locator(`#${id}[open]`).waitFor()
    await page.locator(`#${id}`).getByRole('button', { name: 'Copy timer' }).waitFor()
})

test('the old timers page opens the board', async ({ visit }) => {
    const { page } = await visit('admin', '/intel/timers/active/')
    await page.waitForURL('**/universe/timers/')
    await section(page, 'Active now').waitFor()
})

for (const width of ['desktop', 'phone']) {
    test(`an added timer closes the pop-up, says so in a toast and is on the board @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', UNIVERSE, { width })
        const name = `Toast ${width}`
        const day = new Date(Date.now() + 3 * 86_400_000).toISOString().slice(0, 10).replaceAll('-', '.')
        await add_timer(page).first().click()
        const dialog = page.getByRole('dialog').filter({ has: page.locator('form.timer-add'), visible: true })
        await dialog.locator('textarea[name="text"]').fill(`Amamake - ${name}\n102 km\nReinforced until ${day} 10:44:05`)
        await dialog.getByRole('button', { name: 'Next' }).click()
        await dialog.locator('select[name="structure_type"]').selectOption('fortizar')
        await dialog.locator('select[name="state"]').selectOption('armor')
        await dialog.getByRole('button', { name: 'Next' }).click()
        await dialog.locator('input[name="corporation_name"]').fill('Ember Forge')
        await dialog.getByRole('button', { name: 'Add timer' }).click()
        await page.getByRole('status').getByText('Timer added', { exact: true }).waitFor()
        await dialog.waitFor({ state: 'hidden' })
        await row(page, name).first().waitFor()
        await fits(page)
        await shot(page, `timers-added-${width}`)

        // It opens on an empty first step.
        await add_timer(page).first().click()
        assert.equal(await dialog.locator('textarea[name="text"]').inputValue(), '')
    })
}
