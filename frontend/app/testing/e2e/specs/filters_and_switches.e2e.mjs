// One look for a picked filter and one switch (#4131): a picked filter fills yellow, the open view has a yellow
// line under it, and every switch is the round one.

import { assert, test } from '../harness.mjs'

const YELLOW = 'rgb(241, 217, 160)'
const CLEAR = 'rgba(0, 0, 0, 0)'

const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/look-${name}.png` })
}
/** Colors fade in, so wait for the last one. */
const has_look = (locator, wanted) =>
    locator.evaluate(async (element, { background, line }) => {
        const settled = () => {
            const style = getComputedStyle(element)
            return style.backgroundColor === background && style.boxShadow.includes(line)
        }
        for (let tries = 0; tries < 40 && !settled(); tries++) await new Promise((done) => setTimeout(done, 50))
        const style = getComputedStyle(element)
        return { ok: settled(), background: style.backgroundColor, line: style.boxShadow }
    }, wanted)
const is_filled = async (locator) => {
    const look = await has_look(locator, { background: YELLOW, line: '' })
    assert.ok(look.ok, `a picked filter is yellow, not ${look.background}`)
}
const is_underlined = async (locator) => {
    const look = await has_look(locator, { background: CLEAR, line: YELLOW })
    assert.ok(look.ok, `the open view has a yellow line, not ${JSON.stringify(look)}`)
}
const no_sideways_scroll = async (page) => {
    const extra = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    assert.ok(extra <= 1, `the page scrolls ${extra}px sideways`)
}

for (const width of ['desktop', 'phone']) {
    test(`Market seeding: the market is a filter, Basic and Advanced are views @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/market/ops/', { width, expect_status: 200 })
        await is_filled(page.getByRole('navigation', { name: 'Market', exact: true }).locator('[aria-current]'))
        await is_underlined(page.getByRole('navigation', { name: 'View', exact: true }).locator('[aria-current]'))
        await no_sideways_scroll(page)
        await shot(page, `seeding-${width}`)
    })

    test(`D-scan: the picked kind is yellow, and picking another moves it @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/dscan/', { width, expect_status: 200 })
        const filters = page.locator('.dscan-recent').getByRole('group')
        await is_filled(filters.getByRole('button', { name: 'All', exact: true }))
        await filters.getByRole('button', { name: 'Local', exact: true }).click()
        await is_filled(filters.getByRole('button', { name: 'Local', exact: true }))
        assert.equal(await filters.locator('[aria-pressed="true"]').count(), 1)
        await no_sideways_scroll(page)
        await shot(page, `dscan-${width}`)
    })

    test(`Assets: the picked tile is yellow @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/assets/', { width, expect_status: 200 })
        await is_filled(page.locator('.assets-reason[aria-current]'))
        await no_sideways_scroll(page)
        await shot(page, `assets-${width}`)
    })

    test(`Schedule fleet: every switch is round @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/fleets/add', { width, expect_status: 200 })
        const tracks = await page.locator('.switch .slider').evaluateAll((all) => all.map((track) => getComputedStyle(track).borderRadius))
        assert.ok(tracks.length > 0, 'the form has switches')
        assert.deepEqual([...new Set(tracks)], ['999px'])
        await shot(page, `fleet-form-${width}`)
    })
}
