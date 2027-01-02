// Universe as cards, each its own page (#4246, docs/design/retire-intel/README.md).

import { assert, test } from '../harness.mjs'

const cards = (page) => page.locator('.landing-card')
const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/universe-${name}.png`, fullPage: true })
}
const path_of = (page) => new URL(page.url()).pathname

for (const width of ['desktop', 'phone'])
    test(`Universe is six cards, and the path switches between them @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/universe/', { width, expect_status: 200 })
        const names = ['Locations', 'Structures', 'Timers', 'Moons', 'Jump planner', 'Affiliations']
        assert.deepEqual(await cards(page).evaluateAll((links) => links.map((link) => link.querySelector('h2, h3, strong')?.textContent.trim())), names)
        await shot(page, `cards-${width}`)

        await page.locator('ol.crumbs button').first().click()
        const menu = page.locator('a').filter({ hasText: /^\s*(Locations|Structures|Timers|Moons|Jump planner|Affiliations)\s*$/, visible: true })
        await menu.first().waitFor()
        assert.deepEqual((await menu.allInnerTexts()).map((name) => name.trim()), names)
        await shot(page, `menu-${width}`)
        await menu.filter({ hasText: 'Moons' }).click()
        await page.waitForURL('**/universe/moons/')
        await page.getByRole('heading', { level: 1, name: 'Moons' }).waitFor()
    }, { read_only: true })

test('who can open only Locations goes straight to it', async ({ visit }) => {
    for (const persona of ['anonymous', 'outsider']) {
        const { page } = await visit(persona, '/universe/', { expect_status: 200 })
        assert.equal(path_of(page), '/universe/locations/', persona)
    }
}, { read_only: true })

test('old links to a tab open its page', async ({ visit }) => {
    const { page } = await visit('admin', '/universe/', { expect_status: 200 })
    for (const [old, now] of [
        ['#locations', '/universe/locations/'], ['#structures', '/universe/structures/'], ['#timers', '/universe/timers/'],
        ['#moons', '/universe/moons/'], ['#timer-5', '/universe/timers/'],
    ]) {
        await page.goto(new URL('/brs/', page.url()).href)
        await page.goto(new URL(`/universe/${old}`, page.url()).href)
        await page.waitForURL(`**${now}*`)
        assert.equal(new URL(page.url()).hash, old === '#timer-5' ? old : '')
    }
    // The structure browser's filters, and the old timer pages.
    for (const [old, now] of [
        ['/universe/?view=staging', '/universe/locations/?view=staging'],
        ['/structures/?view=staging', '/universe/locations/?view=staging'],
        ['/intel/timers/history/', '/universe/timers/history/'],
        ['/intel/timers/manage/', '/universe/timers/manage/'],
        // Intel went away, and each of its tools has its own home (#4246).
        ['/intel/', '/universe/'],
        ['/intel/moons/Huola/', '/universe/moons/'],
        ['/intel/capitals/', '/universe/affiliations/'],
        ['/intel/combatlog/', '/fleets/history/'],
    ]) {
        await page.goto(new URL(old, page.url()).href)
        const { pathname, search } = new URL(page.url())
        assert.equal(pathname + search, now)
    }
}, { read_only: true })

test('a battle report that was saved says so in a toast', async ({ visit }) => {
    const { page } = await visit('admin', '/brs/e2ebradm/', { expect_status: 200 })
    await page.locator('#brs-report').waitFor()
    const said = (text) => page.getByRole('status').getByText(text, { exact: true }).waitFor()
    await page.getByRole('button', { name: 'Edit', exact: true }).filter({ visible: true }).first().click()
    const dialog = page.getByRole('dialog').filter({ visible: true })
    await dialog.getByRole('button', { name: 'Save' }).click()
    await said('Battle report saved')
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/brs-saved.png` })
})
