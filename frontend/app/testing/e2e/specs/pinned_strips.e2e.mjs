// A page's own button pinned to the foot of a phone screen reaches the edge of
// the screen: the Deployment Update tab sits in the same strip, and the page
// never shows in a gap under the button.

import { assert, test } from '../harness.mjs'

/** Seeded pilots outside the alliance have no deployment to see: draw a tab as tall as the real one. */
const seed_tab = (page) => page.evaluate(() => {
    document.querySelector('.page-dock__update').innerHTML = '<aside class="deployment-update"><span class="deployment-update__tab"></span></aside>'
})

/** freight_ships.e2e.mjs leaves the member's only ship booked, and the picker needs one to move. */
const cancel_haul = async (page) => {
    await page.locator('.ship-picker__dock, .ship-hauls__link').filter({ visible: true }).first().waitFor()
    const cancel = page.getByRole('button', { name: 'Cancel booking', exact: true })
    if (!await cancel.isVisible()) return
    await cancel.click()
    await page.getByRole('dialog').getByRole('button', { name: 'Cancel booking', exact: true }).click()
}

// The LP the member ordered in loyalty_trade.e2e.mjs takes the place of the form to buy, so the admin buys.
const SCREENS = [
    { name: 'Sell LP', persona: 'member', path: '/industry/loyalty/', strip: '.trade-panel__action' },
    { name: 'Buy LP', persona: 'admin', path: '/industry/loyalty/buy/', strip: '.trade-panel__action' },
    { name: 'LP offers', persona: 'member', path: '/industry/loyalty/offers/', strip: '.loyalty-convert__copy' },
    { name: 'Freight ships', persona: 'member', path: '/market/freight/ships/', strip: '.ship-picker__dock', open: cancel_haul },
    { name: 'Freight calculator', cancels: true, persona: 'member', path: '/market/freight/calculator/', strip: '.freight-summary__dock', open: async (page) => {
        await page.getByRole('group', { name: 'Popular routes' }).getByRole('button', { name: 'Jita → Amamake' }).click()
        await page.locator('#freight-m3').fill('10000')
        await page.locator('#freight-collateral').fill('1b')
    } },
    { name: 'Ship orders', persona: 'member', path: '/market/ship-orders/', strip: '.order-picker__dock' },
    { name: 'Join as an associate', persona: 'outsider', path: '/alliance/corporations/associates/bring/', strip: '.associate-join__primary', open: seed_tab },
    { name: 'After action report', persona: 'admin', path: '/fleets/history/124/aar/', strip: '.aar-editor__post' },
    { name: 'Admin request', persona: 'admin', path: '/admin/approve/', strip: '.admin-request__buttons', open: (page) => page.getByRole('link', { name: /^Freight, / }).first().click() },
    { name: 'Doctrine changes', persona: 'admin', path: '/ships/doctrines/edit/1/', strip: '.doctrine-bar', needs_sde: true, open: (page) => page.locator('#name').fill('Changed') },
]

/** What is drawn at a point near the right edge, just above the foot of the screen. */
const at_the_foot = (page, strip) => page.evaluate((selector) => {
    const node = [...document.querySelectorAll(selector)].find((item) => item.checkVisibility())
    const tab = document.querySelector('.deployment-update__tab')
    const { top, bottom } = node.getBoundingClientRect()
    const under = document.elementFromPoint(window.innerWidth - 24, window.innerHeight - 6)
    return {
        covered: node === under || node.contains(under),
        under: under?.className,
        buttons_end: Math.max(...[...node.querySelectorAll('.button')].map((button) => button.getBoundingClientRect().bottom)),
        tab_top: tab.getBoundingClientRect().top,
        top, bottom, window: window.innerHeight,
    }
}, strip)

for (const { name, persona, path, strip, open, cancels = false, ...options } of SCREENS)
    test(`${name}: nothing shows under the pinned button @phone`, async ({ visit, allow }) => {
        allow(/ERR_ABORTED|cancelled/i)
        // Each change to the calculator cancels the quote before it (`hx-sync="this:replace"`), and htmx logs the cancelled one.
        if (cancels) allow(/htmx:(sendAbort|afterRequest)/)
        const { page } = await visit(persona, path, { width: 'phone', expect_status: 200 })
        if (open !== seed_tab) await page.locator('.deployment-update__tab').waitFor()
        await open?.(page)
        await page.locator(strip).filter({ visible: true }).first().waitFor()
        await page.waitForTimeout(300)
        const seen = await at_the_foot(page, strip)
        if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/strip-${name.replaceAll(' ', '-')}.png` })
        assert.ok(seen.covered, `the page shows under the button: ${JSON.stringify(seen)}`)
        assert.ok(seen.buttons_end <= seen.tab_top + 12, `the button is under the tab: ${JSON.stringify(seen)}`)
    }, options)
