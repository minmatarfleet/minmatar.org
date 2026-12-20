// The chief's membership review (docs/tribes/membership-review.md) on the
// seeded Capitals / Dreads group (backend/app/management/commands/
// _membership_review.py), as the admin, its chief. Every pilot is invented.
// The last test declines the applicant persona, so it runs last.

import { assert, test } from '../harness.mjs'

const PAGE = '/alliance/tribes/901/950/members/'
const GROUP = '/alliance/tribes/901/950/'

for (const width of ['desktop', 'phone']) {
    test(`a chief sees why each request qualifies @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', PAGE, { width, expect_status: 200 })
        const queue = page.locator('#membership-panel-requests .membership-queue')
        assert.equal(await queue.locator('[data-queue-row]').count(), 3)
        // The oldest request opens first: his only Naglfar is in Jita.
        const review = page.locator('#membership-review-requests')
        await review.getByRole('heading', { name: 'Teo Harrowind' }).waitFor()
        assert.match(await queue.locator('[aria-current="true"]').innerText(), /UNQUALIFIED/i)
        const text = await review.innerText()
        assert.match(text, /Jita IV - Moon 4/)
        assert.match(text, /Still on trial/)
        const box = await page.locator('.membership-page__layout').first().boundingBox()
        assert.ok(box && box.x + box.width <= page.viewportSize().width + 1, 'the review overflows the page')
    })
}

test('a chief reads the trial and the earlier decline', async ({ visit }) => {
    const { page } = await visit('admin', PAGE, { expect_status: 200 })
    await page.locator('.membership-queue a', { hasText: 'Vessa Korder' }).first().click()
    const review = page.locator('#membership-review-requests')
    await review.getByRole('heading', { name: 'Vessa Korder' }).waitFor()
    await review.getByRole('tab', { name: /Background/ }).click()
    const background = review.locator('[role="tabpanel"]:visible')
    await background.getByText('Trial summary').waitFor()
    assert.match(await background.innerText(), /promoted by Test Pilot/)
    await review.getByRole('tab', { name: /History/ }).click()
    assert.match(await review.locator('[role="tabpanel"]:visible').innerText(), /Your Naglfar is in Jita/)
})

test('a decline with a wait reaches the pilot', async ({ visit }) => {
    const { page } = await visit('admin', PAGE, { expect_status: 200 })
    const review = page.locator('#membership-review-requests')
    await review.getByRole('heading', { name: 'Teo Harrowind' }).waitFor()
    await review.getByRole('button', { name: 'Deny' }).click()
    const dialog = page.getByRole('dialog').filter({ hasText: 'Deny Teo Harrowind' })
    await dialog.getByText('14 days').click()
    // The reason the chief picks fills the message (the Discord DM).
    assert.match(await dialog.locator('textarea').inputValue(), /Move a Naglfar to staging/)
    assert.match(await dialog.innerText(), /can apply again from /)
    await Promise.all([page.waitForEvent('load'), dialog.getByRole('button', { name: 'Deny', exact: true }).click()])
    await page.getByRole('status').filter({ hasText: 'Declined.' }).waitFor()
    assert.equal(await page.locator('#membership-panel-requests [data-queue-row]').count(), 2)

    const pilot = await visit('applicant', GROUP, { expect_status: 200 })
    const declined = pilot.page.locator('.tribe-group-declined')
    await declined.waitFor()
    assert.match(await declined.innerText(), /Test Pilot declined your application/)
    assert.match(await declined.innerText(), /Move a Naglfar to staging and apply again/)
    assert.equal(await pilot.page.getByRole('button', { name: /^Apply from / }).isDisabled(), true)
})
