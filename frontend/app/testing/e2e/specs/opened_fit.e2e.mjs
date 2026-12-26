// One opened fit (#3802), in the viewer and on its own page: does it fit me,
// can I buy it, who flies it. "Fitter Main" is short of CPU, "Fitter Alt" isn't.

import { assert, test } from '../harness.mjs'

const NAME = 'Rail Links Brutix'
const SDE = { needs_sde: true }

async function fit_path(page) {
    const link = page.locator(`a[href*="/ships/fittings/normal/"][aria-label*="${NAME}"]`)
    return new URL(await link.first().getAttribute('href'), page.url()).pathname
}

async function open_page(visit, who, options = {}) {
    const list = await visit(who, '/ships/fittings/', { expect_status: 200 })
    return visit(who, await fit_path(list.page), { expect_status: 200, ...options })
}

for (const width of ['desktop', 'phone']) {
    test(`the page says it doesn't fit and which swaps would do @${width}`, async ({ visit }) => {
        const { page } = await open_page(visit, 'fitter', { width })
        await page.getByRole('heading', { name: NAME, level: 1 }).waitFor()
        const check = page.getByRole('region', { name: 'Does it fit' })
        await check.getByRole('heading', { name: 'It doesn’t fit' }).waitFor()
        assert.match(await check.innerText(), /\d over/)
        await check.getByRole('button', { name: 'Copy with swaps' }).waitFor()
        const swaps = check.locator('.fitting-check__swaps')
        assert.equal(await swaps.evaluate((el) => el.open), width === 'desktop')
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
        assert.ok(overflow <= 0, `the page is ${overflow}px too wide`)
    }, SDE)
}

test('another character is checked in place, and Copy turns red', async ({ visit }) => {
    const { page } = await open_page(visit, 'fitter')
    const copy = page.locator('#fitting-copy-header button').first()
    assert.equal(await copy.evaluate((el) => el.dataset.variant), 'secondary')
    await page.getByRole('button', { name: 'Fitter Main, pick another character' }).click()
    await page.getByRole('button', { name: 'Fitter Alt', exact: true }).click()
    await page.getByRole('heading', { name: 'It fits', exact: true }).waitFor()
    await page.getByRole('button', { name: 'Fitter Alt, pick another character' }).waitFor()
    assert.equal(await page.locator('#fitting-copy-header button').first().evaluate((el) => el.dataset.variant), 'primary')
}, SDE)

test('the skill plan is the pilot’s own, with the whole plan behind a switch', async ({ visit }) => {
    const { page } = await open_page(visit, 'fitter')
    await page.getByRole('tab', { name: 'Skill plan' }).click()
    const plan = page.locator('#fitting-skill-plan')
    const whole = plan.getByText(/^[\d,]+ SP$/)
    assert.equal(await whole.isVisible(), false)
    await plan.getByText('Hide skills Fitter Main has').click()
    await whole.waitFor()
    await page.getByRole('button', { name: 'Fitter Main, pick another character' }).click()
    await page.getByRole('button', { name: 'Fitter Alt', exact: true }).click()
    await plan.getByText('Hide skills Fitter Alt has').waitFor()
    await plan.getByText('Nothing left to train').first().waitFor()
    assert.equal(await page.getByRole('tab', { name: 'Skill plan' }).getAttribute('aria-selected'), 'true')
}, SDE)

test('on a phone Buy and Pilots are tabs', async ({ visit }) => {
    const { page } = await open_page(visit, 'fitter', { width: 'phone' })
    const supply = page.getByRole('region', { name: 'Buy it' })
    assert.equal(await supply.isVisible(), false)
    await page.getByRole('tab', { name: 'Buy' }).click()
    await supply.getByText('2 for sale').waitFor()
    await supply.getByText('from 295M ISK').waitFor()
    assert.equal(await page.getByRole('region', { name: 'Does it fit' }).isVisible(), false)
    await page.getByRole('tab', { name: 'Pilots' }).click()
    await page.getByRole('region', { name: 'Who flies it' }).getByText('Fitter Alt').waitFor()
}, SDE)

async function open_viewer(visit, who, width) {
    const list = await visit(who, '/ships/doctrines/list/', { expect_status: 200 })
    const href = await list.page.getByRole('link', { name: 'Rail Links' }).first().getAttribute('href')
    const { page } = await visit(who, href, { width, expect_status: 200 })
    await page.locator('.doctrine-ship').first().getByRole('heading').click()
    const dialog = page.locator('dialog.fitting-view')
    await dialog.getByRole('region', { name: 'Does it fit' }).waitFor()
    return { page, dialog }
}

test('the viewer shows the same, with Copy and Share in its header', async ({ visit }) => {
    const { dialog } = await open_viewer(visit, 'fitter', 'desktop')
    await dialog.locator('header').getByText('Flies behind the fleet').waitFor()
    await dialog.locator('header').getByRole('button', { name: 'Copy' }).waitFor()
    await dialog.getByRole('region', { name: 'Buy it' }).waitFor()
    await dialog.getByRole('region', { name: 'Who flies it' }).waitFor()
    assert.equal(await dialog.getByRole('tab').count(), 2)
}, SDE)

test('the viewer on a phone keeps Copy in reach and goes back', async ({ visit }) => {
    const { page, dialog } = await open_viewer(visit, 'fitter', 'phone')
    const bar = dialog.locator('#fitting-copy-bar')
    await bar.getByRole('button', { name: 'Copy with swaps' }).waitFor()
    const box = await bar.boundingBox()
    assert.ok(box.y + box.height <= page.viewportSize().height, 'the bar is below the screen')
    await dialog.getByRole('button', { name: 'Back' }).click()
    await dialog.waitFor({ state: 'hidden' })
}, SDE)

test('signed out the skill plan is skill points only', async ({ visit }) => {
    const { page } = await open_page(visit, 'anonymous', { width: 'phone' })
    await page.getByRole('tab', { name: 'Skill plan' }).click()
    const plan = page.locator('#fitting-skill-plan')
    await plan.getByText(/^[\d,]+ SP$/).waitFor()
    await plan.getByRole('button', { name: 'Copy skill plan' }).waitFor()
    assert.doesNotMatch(await plan.innerText(), /days|Hide skills/)
}, SDE)

test('signed out it is every skill at V, with no pilots', async ({ visit }) => {
    const { page } = await open_page(visit, 'anonymous')
    await page.getByText('Every skill at V').waitFor()
    await page.getByRole('link', { name: 'Sign in to use your skills' }).waitFor()
    assert.equal(await page.getByRole('region', { name: 'Who flies it' }).count(), 0)
}, SDE)
