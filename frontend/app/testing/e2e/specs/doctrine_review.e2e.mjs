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
    await page.getByRole('status').filter({ hasText: 'Approved: AC Rifter is updated.' }).waitFor()
    assert.equal(await queue_rows(page).count(), 1)
    assert.match(await page.locator('[aria-current="true"]').innerText(), /Home Fortizar/)
})

/** The seeded change to AC Rifter, approved: an earlier test may have done it. */
async function approve_rifter(visit) {
    const { page } = await visit('admin', PAGE, { expect_status: 200 })
    if (await queue_rows(page).filter({ hasText: 'AC Rifter' }).count() === 0) return
    await page.getByRole('button', { name: 'Approve' }).click()
    await page.getByRole('status').filter({ hasText: 'Approved: AC Rifter is updated.' }).waitFor()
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
