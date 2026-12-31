// Pilot achievements (#3869): stamps on the account page, another pilot's page,
// and the window a deployment stamp opens. Seeded by _achievements.py.

import { assert, test } from '../harness.mjs'

const shot = async (page, name, width) => {
    if (!process.env.E2E_SHOTS) return
    await page.waitForTimeout(800)
    await page.screenshot({ path: `${process.env.E2E_SHOTS}/achievements-${name}-${width}.png`, fullPage: name !== 'window' })
}
const no_sideways_scroll = async (page) => {
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    assert.ok(overflow <= 0, `the page scrolls sideways by ${overflow}px`)
}
const headings = (page) => page.locator('.stamp-sheet h2').filter({ visible: true }).allInnerTexts()
const upper = (texts) => texts.map((text) => text.toUpperCase())

for (const width of ['desktop', 'phone']) {
    test(`the stamps are on the Achievements tab, not on Characters @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/account/', { width, expect_status: 200 })
        await page.locator('#pilots-list').waitFor()
        assert.equal(await page.locator('.stamp').filter({ visible: true }).count(), 0)
        await no_sideways_scroll(page)
        await shot(page, 'characters', width)
        await page.getByRole('tab', { name: 'Achievements' }).click()
        await page.locator('.stamp-sheet').first().waitFor()
        assert.deepEqual(upper(await headings(page)), ['DEPLOYMENTS', 'FLEET ROLES', 'WEEKLY TOPS'])
        await no_sideways_scroll(page)
        await shot(page, 'account', width)
    })

    test(`a deployment stamp opens its window, and a name in it that pilot's page @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/account/#achievements', { width, expect_status: 200 })
        await page.getByRole('button', { name: /Open .*Auga/ }).click()
        const opened = page.locator('.deployment-window')
        await opened.getByText('of 96 fleets').waitFor()
        assert.equal(await opened.count(), 1, 'only the opened window is loaded')
        await shot(page, 'window', width)
        await opened.getByRole('link', { name: /Member Pilot/ }).click()
        await page.getByRole('heading', { level: 1, name: 'Member Pilot' }).waitFor()
        assert.match(page.url(), /\/alliance\/pilots\/\d+\/$/)
        assert.deepEqual(upper(await headings(page)), ['DEPLOYMENTS', 'FLEET ROLES'])
        await no_sideways_scroll(page)
        await shot(page, 'few', width)
    })

    test(`a pilot with no stamps sees how to earn the first @${width}`, async ({ visit }) => {
        const { page } = await visit('joiner', '/account/#achievements', { width, expect_status: 200 })
        await page.getByRole('heading', { name: 'Earn your first stamp' }).waitFor()
        await no_sideways_scroll(page)
        await shot(page, 'new', width)
        // They are in no corporation of ours, and can't open the fleets.
        await page.locator('.first-stamp').getByRole('link', { name: 'Find a corporation' }).click()
        await page.waitForURL(/\/alliance\/corporations\//)
    })
}

test('a pilot page is closed to visitors from outside', async ({ visit }) => {
    await visit('outsider', '/alliance/pilots/1/', { expect_status: 403 })
})
