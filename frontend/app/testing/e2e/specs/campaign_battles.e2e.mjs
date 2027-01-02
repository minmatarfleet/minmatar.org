// The campaign Battles tab on the seeded "E2E Push" campaign (backend seed_e2e,
// which runs seed_campaign_battles): a 52.3B battle over three hours and two
// systems, a mixed-sides battle the same day, a third party's battle next to
// ours, a report with unknown sides the day before, and a report from before
// the campaign's start (in its own day, like any other).

import { assert, test } from '../harness.mjs'

const PATH = '/campaigns/e2e-push/'
const PANEL = '#campaign-battles'

/** Open the tab and wait for the list. */
async function open_battles(visit, { width = 'desktop', query = '' } = {}) {
    const { page } = await visit('anonymous', `${PATH}${query}#battles`, { width, expect_status: 200 })
    await page.locator(`${PANEL} .campaign-battle-list`).waitFor({ timeout: 30_000 })
    return page
}

/** Click, and wait for the tab to come back from the server. */
async function swap(page, locator) {
    await Promise.all([
        page.waitForResponse((response) => response.url().includes('/partials/campaign_battles_component')),
        locator.click(),
    ])
    await page.locator(`${PANEL} .campaign-battle-list, ${PANEL} .campaign-battles-empty`).first().waitFor()
}

test('battles group by day, and system rows sit under their battle', async ({ visit }) => {
    const page = await open_battles(visit)
    const days = page.locator(`${PANEL} .campaign-battle-day h3`)
    assert.ok((await days.count()) >= 2, 'expected a heading per day')
    assert.doesNotMatch(await page.locator(PANEL).innerText(), /Undisclosed phase|Before public announcement|Mixed sides|br\.evetools/i)
    // Every battle opens its battle report.
    const views = page.locator(`${PANEL} .campaign-battle-links__view`)
    assert.ok((await views.count()) >= 2, 'expected a View link per battle')
    for (const href of await views.evaluateAll((links) => links.map((link) => link.getAttribute('href'))))
        assert.match(href, /^\/(brs\/[^/]+|campaigns\/e2e-push\/battles\/\d+\/report)\/$/)

    const major = page.locator(`${PANEL} .campaign-battle--major`).first()
    assert.match(await major.innerText(), /52\.3B/)
    const toggle = major.getByRole('button', { name: /Show the systems/ })
    assert.equal(await major.locator('.campaign-battle__systems').isVisible(), false)
    await toggle.click()
    await major.locator('.campaign-battle__systems').waitFor()
    assert.equal(await major.locator('.campaign-battle__system-row').count(), 2)
})

test('a filter changes the list, the stats and the page URL', async ({ visit }) => {
    const page = await open_battles(visit)
    await swap(page, page.locator(PANEL).getByRole('button', { name: '50B+' }))
    assert.equal(await page.locator(`${PANEL} .campaign-battle`).count(), 1)
    assert.match(await page.locator(`${PANEL} .campaign-battles-stats`).innerText(), /1\s*Battles/i)
    assert.match(page.url(), /size=huge/)

    await swap(page, page.locator(PANEL).getByRole('button', { name: 'Clear filters' }).first())
    assert.ok((await page.locator(`${PANEL} .campaign-battle`).count()) > 1)
})

test('the view switch keeps the filters, and the day strip filters in Advanced', async ({ visit }) => {
    const page = await open_battles(visit, { query: '?size=medium' })
    await swap(page, page.locator('#campaign-battles-view-compact'))
    assert.match(page.url(), /view=compact/)
    assert.match(page.url(), /size=medium/)

    await swap(page, page.locator('#campaign-battles-view-advanced'))
    const day = page.locator(`${PANEL} .campaign-battle-days__day`).last()
    await swap(page, day)
    assert.match(page.url(), /day=\d{4}-\d{2}-\d{2}/)
    assert.equal(await page.locator(`${PANEL} .campaign-battle-days__day--active`).count(), 1)
})

for (const [label, topic] of [['How we count battles', /How we count battles/]]) {
    test(`the ${label} dialog opens and closes by keyboard`, async ({ visit }) => {
        const page = await open_battles(visit)
        await page.locator(PANEL).getByRole('button', { name: label }).first().focus()
        await page.keyboard.press('Enter')
        // The site modal (show_modal) holds the help partial.
        const dialog = page.locator('.campaign-battle-help').filter({ hasText: topic })
        await dialog.waitFor({ timeout: 15_000 })
        await page.keyboard.press('Escape')
        // The site modal fades out and stays in the page.
        await page.waitForFunction(() =>
            getComputedStyle(document.querySelector('.campaign-battle-help').closest('.dialog')).opacity === '0')
    })
}

test('a third party fighting next to ours shows the near line', async ({ visit }) => {
    const page = await open_battles(visit)
    const show = page.locator(`${PANEL} .campaign-battle-day__show`).first()
    await Promise.all([
        page.waitForResponse((response) => response.url().includes('tp=1')),
        show.click(),
    ])
    const third = page.locator(`${PANEL} .campaign-battle--third-party`).first()
    await third.waitFor()
    assert.match(await third.innerText(), /Not us/)
    assert.match(await third.innerText(), /next to our fight at \d{2}:\d{2}/)
})

test('on a phone the Filters sheet works and nothing overflows', async ({ visit }) => {
    const page = await open_battles(visit, { width: 'phone' })
    assert.equal(await page.locator(`${PANEL} .campaign-battles-filter-bar`).isVisible(), false)
    await page.locator(`${PANEL} .campaign-battles-sheet`).getByRole('button', { name: /Filters/ }).click()
    await swap(page, page.locator(`${PANEL} .campaign-battles-sheet`).getByText('Third parties'))
    assert.match(page.url(), /show=third_party/)
    assert.match(await page.locator(PANEL).innerText(), /Not us/)
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    assert.ok(overflow <= 0, `the page overflows by ${overflow}px`)
})

for (const width of ['desktop', 'phone']) {
    test(`a refused battle report says why in the pop-up, and a saved setting is a toast @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', `${PATH}#battles`, { width, expect_status: 200 })
        await page.locator(PANEL).getByRole('button', { name: 'Add battle report' }).click()
        const link = page.getByLabel('br.evetools or zKillboard related link').last()
        await link.fill('https://example.com/not-a-report')
        await page.getByRole('button', { name: 'Add report' }).last().click()
        const reason = page.locator('#campaign-battles-report-error')
        await reason.filter({ hasText: /\w/ }).waitFor()
        assert.equal(await link.inputValue(), 'https://example.com/not-a-report', 'the link is kept')
        assert.equal(await page.locator('.toasts__toast').count(), 0)
        if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/report-${width}.png` })

        // A space at the end is trimmed, so the seeded campaign stays as it was.
        const settings = (await visit('admin', `${PATH}?section=basics#settings`, { width, expect_status: 200 })).page
        const tagline = settings.locator('[name="tagline"]')
        await tagline.fill(`${await tagline.inputValue()} `)
        await settings.getByRole('button', { name: 'Save', exact: true }).click()
        await settings.getByRole('status').getByText('General settings saved').waitFor()
        if (process.env.E2E_SHOTS) await settings.screenshot({ path: `${process.env.E2E_SHOTS}/settings-${width}.png` })
    })
}
