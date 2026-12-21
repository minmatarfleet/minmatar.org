// The doctrine review stream on the two seeded fitting changes
// (backend/app/management/commands/seed_e2e.py), as the admin. The last test
// decides one, so it runs last.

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
