// Capital intel (FCs and intel scouts) on the seeded tracked alliance "E2E Hostiles".
// The "fc" persona is in Pulse / Fleet Commanders and is no superuser.
// Adding a target looks the alliance up on ESI, so it is not driven here.

import { assert, test } from '../harness.mjs'

const ALLIANCE_PATH = '/intel/capitals/99000901/'
const shot = (name) => `${process.env.E2E_SHOTS ?? '/tmp'}/capitals-${name}.png`

const fits = async (page) =>
    assert.ok(
        await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1),
        'the page overflows sideways',
    )

for (const width of ['desktop', 'phone']) {
    test(`an FC reads the overview and checks a Local list @${width}`, async ({ visit }) => {
        const { page } = await visit('fc', '/intel/capitals/', { width, expect_status: 200 })
        assert.match(await page.textContent('main'), /E2E Hostiles/)
        await fits(page)
        await page.screenshot({ path: shot(`overview-${width}`), fullPage: true })

        await page.getByRole('tab', { name: /Local check/ }).click()
        await page.locator('#capital-check-text').fill('Dread Active\nNobody Special')
        await page.locator('#capital-check-text').press('Tab')
        // Name what went wrong if the check never answers (#3578), rather than only timing out on the result.
        const focused = await page.evaluate(() => document.activeElement?.outerHTML.slice(0, 120))
        const answered = page
            .waitForResponse((response) => response.url().includes('/partials/capital_check_component'))
            .catch(() => null)
        await page.keyboard.press('Enter')
        const answer = await answered
        assert.ok(answer, `Enter sent no Local check (focus was on ${focused}; the page is ${page.url()})`)
        assert.equal(answer.status(), 200, `the Local check answered HTTP ${answer.status()}`)
        await page.locator('#capital-check-result').getByText('1 / 2').waitFor()
        await fits(page)
        await page.screenshot({ path: shot(`check-${width}`), fullPage: true })

        await page.getByRole('tab', { name: /Tracked/ }).click()
        await page.locator('#capital-targets table').waitFor()
        await fits(page)
        await page.screenshot({ path: shot(`targets-${width}`), fullPage: true })
        // Stop tracking is reachable without scrolling the table sideways.
        const stop = await page.locator('#capital-targets').getByRole('button', { name: 'Stop tracking' }).boundingBox()
        assert.ok(stop.x + stop.width <= (await page.evaluate(() => window.innerWidth)), 'Stop tracking is cut off')

        // Stop tracking asks first, naming the alliance; cancelling keeps it.
        await page.locator('#capital-targets').getByRole('button', { name: 'Stop tracking' }).click()
        const dialog = page.getByRole('dialog').filter({ hasText: 'Pilots already found are kept.' })
        await dialog.waitFor()
        assert.match(await dialog.textContent(), /E2E Hostiles/)
        await page.waitForTimeout(600)
        await page.screenshot({ path: shot(`stop-${width}`) })
        await dialog.getByRole('button', { name: 'Cancel' }).click()
        await dialog.waitFor({ state: 'hidden' })
        assert.match(await page.textContent('#capital-targets table'), /E2E Hostiles/)
    })

    test(`an FC filters an alliance's pilots @${width}`, async ({ visit }) => {
        const { page } = await visit('fc', ALLIANCE_PATH, { width, expect_status: 200 })
        const main = page.locator('main')
        await main.getByText('Dread Active').waitFor()
        assert.ok(!(await main.getByText('Carrier Gone').isVisible()), 'a moved-on pilot shows as active')
        await fits(page)
        await page.screenshot({ path: shot(`pilots-${width}`), fullPage: true })

        const download = page.waitForEvent('download')
        await main.getByRole('button', { name: 'Export CSV' }).click()
        const csv = await (await (await download).createReadStream()).toArray()
        const lines = Buffer.concat(csv).toString().split('\n')
        assert.match(lines[0], /Pilot.*Corporation.*Hulls/)
        assert.equal(lines.length, 2, 'the CSV has the header and the one active pilot')

        const phone = width === 'phone'
        const options = page.locator(phone ? '.filter-sheet .filter-option:visible' : '.filter-panel:visible .filter-option')
        const show_list = async () => phone && page.getByRole('button', { name: 'Show the list' }).click()
        // Beside the menus the row of views may not fit; then it is a menu too.
        await main.locator('.filter-line__phone, .filter-line__tight').locator('button:visible').first().click()
        await options.filter({ hasText: 'Moved on' }).click()
        await show_list()
        await main.getByText('Carrier Gone').waitFor()
        assert.match(await main.textContent(), /E2E Elsewhere/)
        assert.ok(!(await main.getByText('Dread Active').isVisible()))

        // Filters that match nobody say so instead of showing a bare header.
        const none = main.getByText('No pilot matches these filters')
        assert.ok(!(await none.isVisible()))
        await (phone ? main.locator('.filter-line__button:visible') : main.locator('.filter-menu__button:visible', { hasText: 'Hulls' })).click()
        await options.filter({ hasText: /^\s*Super\s*$/ }).click()
        await show_list()
        await none.waitFor()
    })
}

test('a pilot without the feature is refused', async ({ visit }) => {
    await visit('member', '/intel/capitals/', { expect_status: 403 })
    await visit('member', ALLIANCE_PATH, { expect_status: 403 })
})
