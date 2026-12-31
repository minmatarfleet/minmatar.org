import { assert, test } from '../harness.mjs'

// Seeded by backend/app/management/commands/_supply_chain.py. The first visit
// starts the count on the server, so the figures come by the page's own polling.
const LIST = '/industry/products/'
const rows = (page) => page.locator('.products-table__row:visible')
const names = async (page) => (await rows(page).locator('a').allTextContents()).map((name) => name.trim())
const ready = (page) => page.locator('.products-table').waitFor({ timeout: 30_000 })

/** For the pull request: `E2E_SHOTS=/tmp/shots`. */
const shot = async (page, name, fullPage = false) => {
    if (process.env.E2E_SHOTS) {
        await page.waitForTimeout(600)
        await page.screenshot({ path: `${process.env.E2E_SHOTS}/supply-${name}.png`, animations: 'disabled', fullPage })
    }
}

const fits = async (page) => {
    const [content, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth])
    assert.ok(content <= screen, `the page is ${content}px wide on a ${screen}px screen`)
}

for (const width of ['desktop', 'phone']) {
    test(`Supply Chain: ships by the ISK they move, and the page of one (${width})`, async ({ visit }) => {
        const { page } = await visit('member', LIST, { width })
        await ready(page)
        assert.deepEqual((await names(page)).slice(0, 2), ['Revelation', 'Typhoon'])
        assert.equal((await names(page)).length, 20, 'the first 20 rows')
        await shot(page, `${width}-ships`)
        await fits(page)

        await page.mouse.wheel(0, 4000)
        await rows(page).nth(23).waitFor()
        if (width === 'desktop')
            assert.equal(await page.getByRole('columnheader', { name: 'ISK a month' }).evaluate((head) => Math.round(head.parentElement.getBoundingClientRect().top)), 0, 'the header stays')
        await shot(page, `${width}-scrolled`)

        await page.getByRole('link', { name: 'Vexor', exact: true }).click()
        await page.getByRole('heading', { name: 'Each week' }).waitFor()
        await page.getByRole('heading', { name: 'Who builds it' }).waitFor()
        await page.getByRole('link', { name: 'Tritanium' }).waitFor()
        await page.getByText('540,000').waitFor()
        await page.getByRole('link', { name: 'Plan a build' }).first().waitFor()
        await shot(page, `${width}-ship`, true)
        await fits(page)
    })

    test(`Supply Chain: one way and one type (${width})`, async ({ visit }) => {
        const { page } = await visit('member', LIST, { width })
        await ready(page)
        if (width === 'phone') {
            await page.getByRole('button', { name: /^Filters/ }).click()
            const sheet = page.locator('.filter-sheet:visible')
            await sheet.getByText('Contracts').click()
            await sheet.getByText('Battleship').click()
            await shot(page, 'phone-filters')
            await sheet.getByRole('button', { name: /^Show \d+ ships$/ }).click()
            await sheet.waitFor({ state: 'detached' }).catch(() => sheet.waitFor({ state: 'hidden' }))
        } else {
            await page.getByText('Contracts', { exact: true }).first().click()
            await page.getByRole('button', { name: 'Type' }).click()
            // The label, as a pilot presses it: the box itself is a hidden pixel that moves while the menu opens.
            const battleship = page.getByRole('checkbox', { name: /^Battleship/ })
            await page.locator('label').filter({ has: battleship }).click()
        }
        await page.waitForFunction(() => document.querySelectorAll('.products-table__row:not([hidden])').length === 7)
        assert.equal((await names(page))[0], 'Typhoon')
        assert.ok(!(await names(page)).includes('Dominix'), 'a ship with no contracts drops out')
        await shot(page, `${width}-one-way`)
    })
}

test('Supply Chain: a material is sold to buyback, and an open order can be claimed', async ({ visit }) => {
    const { page } = await visit('member', `${LIST}?tab=materials`)
    await ready(page)
    await page.getByRole('link', { name: 'Sell to buyback' }).first().waitFor()
    await shot(page, 'desktop-materials')
    await page.getByRole('link', { name: 'Tritanium', exact: true }).click()
    await page.getByRole('heading', { name: 'Used in' }).waitFor()
    assert.equal(await page.getByRole('link', { name: 'Plan a build' }).count(), 0)
    await shot(page, 'desktop-material', true)

    await page.goto(new URL(LIST, page.url()).href)
    await ready(page)
    await page.getByRole('searchbox', { name: 'Search ships' }).fill('rifter')
    await page.getByRole('link', { name: 'Rifter', exact: true }).click()
    await page.getByRole('link', { name: /^Claim: \d+ / }).click()
    await page.waitForURL(/\/industry\/orders\/3531\//)
})

test('Supply Chain: visitors get the names and no figures', async ({ visit }) => {
    for (const width of ['desktop', 'phone']) {
        const { page } = await visit('anonymous', LIST, { width })
        await page.getByText('See how much ISK moves').waitFor()
        assert.equal(await page.locator('.products-table').count(), 0)
        await shot(page, `${width}-signed-out`)
        await page.getByRole('link', { name: 'Vexor' }).click()
        await page.getByRole('heading', { name: 'How much ISK does it move?' }).waitFor()
        await page.getByText('540,000').waitFor()
        await shot(page, `${width}-signed-out-ship`)
    }
})

test('Supply Chain: the old Build tab opens the product', async ({ visit }) => {
    const { page } = await visit('member', LIST)
    await ready(page)
    const href = await page.getByRole('link', { name: 'Vexor', exact: true }).getAttribute('href')
    await page.goto(new URL(`${href}build/`, page.url()).href)
    assert.equal(new URL(page.url()).pathname, href)
})
