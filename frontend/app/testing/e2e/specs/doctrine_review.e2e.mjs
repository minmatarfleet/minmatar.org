// The doctrine review stream on the two seeded fitting changes
// (backend/app/management/commands/seed_e2e.py), as the admin. The last
// tests decide one and read it back in the fitting's history, so they run last.

import { assert, test } from '../harness.mjs'

const PAGE = '/ships/doctrines/review/'
const queue_rows = (page) => page.getByRole('navigation', { name: 'Pending change requests' }).getByRole('link')

for (const width of ['desktop', 'phone']) {
    test(`a reviewer sees the queue and the open change @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', PAGE, { width, expect_status: 200 })
        assert.equal(await queue_rows(page).count(), 2)
        assert.match(await page.locator('[aria-current="true"]').innerText(), /AC Rifter/)
        const text = await page.locator('#doctrine-change-queue').innerText()
        assert.match(text, /With an AI assistant/i)
        assert.match(text, /New guide text for AC Rifter/)
        const box = await page.locator('.change-stream').boundingBox()
        assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'the stream overflows the page')
    })
}

for (const [width, side_by_side] of [[1920, true], [1280, true], [1000, false], [390, false]]) {
    test(`a long queue never covers the open change @${width}px`, async ({ visit }) => {
        const { page } = await visit('admin', PAGE, { expect_status: 200 })
        await page.setViewportSize({ width, height: 800 })
        // Two changes are seeded: repeat the last row until the queue is far taller than the window.
        await page.locator('.change-stream__list').evaluate((list) => {
            for (let i = 0; i < 30; i++) list.append(list.lastElementChild.cloneNode(true))
        })
        const open = page.locator('.change-stream__open')
        // Taller than the window, as a real diff is, so the queue has somewhere to stick.
        await open.evaluate((el) => { el.style.minHeight = '2000px' })

        for (const scroll of [0, 300, 900]) {
            // Both in one go: the page above can still move after the resize, between two calls.
            const [a, b] = await page.evaluate((top) => {
                window.scrollTo(0, top)
                return ['.change-stream__queue', '.change-stream__open']
                    .map((selector) => document.querySelector(selector).getBoundingClientRect().toJSON())
            }, scroll)
            const beside = a.x + a.width <= b.x
            assert.equal(beside, side_by_side, `scrolled ${scroll}px: queue ${JSON.stringify(a)}, open ${JSON.stringify(b)}`)
            assert.ok(beside || a.y + a.height <= b.y, `scrolled ${scroll}px, the queue covers the open change`)
            assert.ok(a.height <= 800, 'the queue is taller than the window')
        }
    })
}

test('opening a change far down a long queue keeps its row in view', async ({ visit }) => {
    const { page } = await visit('admin', PAGE, { expect_status: 200 })
    await page.route('**/partials/doctrine_change_queue_component/**', async (route) => {
        const response = await route.fetch()
        const filler = '<li><a class="change-stream__row" href="#">Filler</a></li>'.repeat(60)
        await route.fulfill({ response, body: (await response.text()).replace(/<ul[^>]*change-stream__list[^>]*>/, (ul) => ul + filler) })
    })
    await queue_rows(page).filter({ hasText: 'Home Fortizar' }).click()
    await page.getByText('New guide text for [FL33T] Home Fortizar').waitFor()
    assert.equal(await queue_rows(page).count(), 62)
    await page.waitForFunction(() => {
        const queue = document.querySelector('.change-stream__queue').getBoundingClientRect()
        const row = document.querySelector('.change-stream__queue [aria-current]').getBoundingClientRect()
        return row.top >= queue.top && row.bottom <= queue.bottom
    }, null, { timeout: 5000 })
    assert.equal(await page.evaluate(() => window.scrollY), 0, 'the page scrolled too')
})

test('the URL opens the same change again', async ({ visit }) => {
    const { page } = await visit('admin', PAGE, { expect_status: 200 })
    await queue_rows(page).filter({ hasText: 'Home Fortizar' }).click()
    await page.getByText('New guide text for [FL33T] Home Fortizar').waitFor()
    assert.match(page.url(), /\?kind=fitting&id=\d+$/)

    const again = await visit('admin', new URL(page.url()).pathname + new URL(page.url()).search, { expect_status: 200 })
    assert.match(await again.page.locator('[aria-current="true"]').innerText(), /Home Fortizar/)
})

test('approving opens the next change', async ({ visit }) => {
    const { page } = await visit('admin', PAGE, { expect_status: 200 })
    await page.getByRole('button', { name: 'Approve' }).click()
    await page.getByRole('status').filter({ hasText: 'Change to AC Rifter approved' }).waitFor()
    assert.equal(await queue_rows(page).count(), 1)
    assert.match(await page.locator('[aria-current="true"]').innerText(), /Home Fortizar/)
})

/** The seeded change to AC Rifter, approved: an earlier test may have done it. */
async function approve_rifter(visit) {
    const { page } = await visit('admin', PAGE, { expect_status: 200 })
    if (await queue_rows(page).filter({ hasText: 'AC Rifter' }).count() === 0) return
    await page.getByRole('button', { name: 'Approve' }).click()
    await page.getByRole('status').filter({ hasText: 'Change to AC Rifter approved' }).waitFor()
}

for (const width of ['desktop', 'phone']) {
    test(`the fitting's history says who approved the change and what it was @${width}`, async ({ visit }) => {
        await approve_rifter(visit)
        // The seed's first fitting. The lists that link to it need the SDE.
        const { page } = await visit('admin', '/ships/fittings/edit/1/', { width, expect_status: 200 })
        assert.match(await page.locator('h1').first().innerText(), /AC Rifter/i)
        const newest = page.locator('#change-history [data-version]').first()
        await newest.waitFor()
        const text = await newest.innerText()
        assert.match(text, /Approved change request · Proposed by/)
        assert.match(text, /The guide was out of date\./)
        assert.match(text, /\+ New guide text for AC Rifter/)
        assert.equal(await newest.getByRole('button').count(), 0, 'the current version offers a restore')

        const first = page.locator('#change-history [data-version]').last()
        await first.getByRole('button', { name: 'Restore this version' }).click()
        await first.getByText('- New guide text for AC Rifter').waitFor()
        const box = await page.locator('#change-history').boundingBox()
        assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'the history overflows the page')
    })
}

for (const width of ['desktop', 'phone']) {
    test(`a fit is retired, and Undo in the toast brings it back @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/ships/fittings/edit/1/', { width, expect_status: 200 })
        await page.getByRole('button', { name: 'Retire now' }).click()
        await page.getByRole('dialog').getByRole('button', { name: 'Retire now' }).click()
        await page.waitForURL('**/ships/fittings/retired/')
        const row = page.locator('#retired-items').getByText('AC Rifter', { exact: true })
        await row.waitFor()
        const said = page.getByRole('status').filter({ hasText: 'AC Rifter retired' })
        await said.waitFor()
        if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/retired-${width}.png`, animations: 'disabled' })
        await said.getByRole('button', { name: 'Undo' }).click()
        await page.getByRole('status').getByText('AC Rifter restored').waitFor()
        await row.waitFor({ state: 'detached' })
    })
}
