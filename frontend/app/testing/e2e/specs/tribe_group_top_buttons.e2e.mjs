// The top of a tribe group page has one job per viewer: pilots apply, chiefs
// invite. Creating a fleet, event or post is on that thing's own tab.

import { assert, test } from '../harness.mjs'

// Lena Corvus ("leader") is this group's chief.
const GROUP = '/alliance/tribes/901/3844'
const CREATE = [
    ['fleets', 'Schedule fleet', /\/fleets\/add\/?\?host=3844$/],
    ['events', 'Create event', /\/alliance\/tribes\/901\/3844\/events\/new\/?$/],
    ['posts', 'Create post', /\/alliance\/propaganda\/new\/editor\/?\?host=3844$/],
]
// On a phone the page's button is in the bar at the bottom.
const top_button = (page, name) => page.getByRole('button', { name }).filter({ visible: true }).first()
const shot = (page, name) => page.screenshot({ path: `${process.env.E2E_SHOTS ?? '/tmp'}/${name}.png` })

for (const width of ['desktop', 'phone']) {
    test(`a chief sees Invite members at the top and creates from each tab @${width}`, async ({ visit }) => {
        const { page } = await visit('leader', GROUP, { width, expect_status: 200 })
        const main = page.locator('main')
        await top_button(page, 'Invite members').waitFor()
        assert.equal(await page.getByRole('button', { name: 'Submit application' }).count(), 0)
        assert.equal(await main.getByRole('button', { name: 'New', exact: true }).count(), 0)
        await shot(page, `tribe-top-chief-${width}`)
        for (const [tab, label, href] of CREATE) {
            const link = main.locator('a', { hasText: label })
            assert.equal(await link.isVisible(), false, `${label} waits on its own tab`)
            // By address: on a phone some tabs are inside More.
            await page.evaluate((hash) => { location.hash = hash }, tab)
            await link.waitFor()
            assert.match(await link.getAttribute('href'), href)
            await shot(page, `tribe-tab-${tab}-${width}`)
        }
    })

    test(`a pilot sees Submit application at the top and nothing to create @${width}`, async ({ visit }) => {
        const { page } = await visit('member', GROUP, { width, expect_status: 200 })
        const main = page.locator('main')
        await top_button(page, 'Submit application').waitFor()
        assert.equal(await page.getByRole('button', { name: 'Invite members' }).count(), 0)
        assert.equal(await main.getByRole('button', { name: 'New', exact: true }).count(), 0)
        for (const [, label] of CREATE)
            assert.equal(await main.locator('a', { hasText: label }).count(), 0, `${label} is for publishers`)
        await shot(page, `tribe-top-pilot-${width}`)
    })
}
