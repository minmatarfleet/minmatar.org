import assert from 'node:assert/strict'

import { test } from '../harness.mjs'

// Tools and D-scan on the shared layouts (#4007, docs/design/page-layouts/).

const PAGES = [
    ['anonymous', '/intel/', 'Tools'],
    ['admin', '/intel/combatlog/', 'Combat log analyzer', 'Analyze combat log'],
    ['fc', '/intel/capitals/', 'Capital intel'],
    ['fc', '/universe/affiliations/alliance/99000901/', 'E2E Hostiles'],
    ['fc', '/universe/affiliations/', 'Affiliations'],
    ['admin', '/universe/affiliations/review/', 'Review who flies for whom'],
    ['member', '/dscan/', 'D-scan'],
]
const shot = (name) => `${process.env.E2E_SHOTS ?? '/tmp'}/layout-tools-${name}.png`

const bar = (page) => page.getByRole('region', { name: 'Page actions' })
const top_of_title = (page) => page.getByRole('heading', { level: 1 }).evaluate((node) => node.getBoundingClientRect().top)
const no_sideways_scroll = async (page) => {
    const [page_width, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth])
    assert.ok(page_width <= screen, `${page.url()} is ${page_width}px wide on a ${screen}px screen`)
}

for (const width of ['desktop', 'phone']) {
    test(`Tools and D-scan pages have the shared header @${width}`, async ({ visit }) => {
        let first
        for (const [who, path, title, button] of PAGES) {
            const { page } = await visit(who, path, { width, expect_status: 200 })
            await page.locator('.page-layout').getByRole('heading', { level: 1, name: title }).waitFor()
            const top = await top_of_title(page)
            first ??= top
            assert.ok(Math.abs(top - first) <= 3, `${path}: the title is at ${top}, not ${first}`)
            await no_sideways_scroll(page)
            if (button) await (width === 'phone' ? bar(page) : page.locator('.page-heading')).getByRole('button', { name: button }).waitFor()
            await page.screenshot({ path: shot(`${path.replaceAll('/', '_')}-${width}`), fullPage: true })
        }
    })
}

test('Tools shows a visitor only the pages they can open', async ({ visit }) => {
    const { page } = await visit('anonymous', '/intel/', { expect_status: 200 })
    const cards = page.locator('main .landing-cards a')
    assert.deepEqual(await cards.evaluateAll((links) => links.map((link) => new URL(link.href).pathname)), ['/intel/combatlog/', '/market/fitting_orders/'])
})

test('a pasted scan is shared from the button that waits in the bar @phone', async ({ visit }) => {
    const { page } = await visit('member', '/dscan/', { width: 'phone', expect_status: 200 })
    await page.setViewportSize({ width: 390, height: 420 })
    await bar(page).getByRole('button', { name: 'Share', exact: true }).waitFor()
    const button = page.locator('.page-form-button').getByRole('button', { name: 'Share', exact: true })
    assert.ok(await button.isDisabled())

    await page.locator('#dscan-text').fill('Test Pilot\nMember Pilot')
    await page.locator('.page-form-button button:not([disabled])').waitFor()
    await page.locator('.page-form-button').scrollIntoViewIfNeeded()
    await bar(page).waitFor({ state: 'hidden' })
    await page.screenshot({ path: shot('dscan-pasted-phone') })
})

test('renaming a bloc changes the title over it', async ({ visit }) => {
    const { page } = await visit('admin', '/universe/affiliations/blocs/1/', { expect_status: 200 })
    const title = page.getByRole('heading', { level: 1 })
    const old_name = (await title.textContent()).trim()
    const name = page.locator('.intel-bloc-settings input[name=name]')
    const save = page.locator('.intel-bloc-settings').getByRole('button', { name: 'Save' })
    await name.fill('The Lantern Bloc')
    await save.click()
    await title.filter({ hasText: 'The Lantern Bloc' }).waitFor()
    assert.equal(await title.getByRole('link').count(), 1)
    // Back to its seeded name for the specs after this one.
    await name.fill(old_name)
    await save.click()
    await title.filter({ hasText: old_name }).waitFor()
})
