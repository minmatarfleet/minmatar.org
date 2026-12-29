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

test('the URL holds the tab, the pilot, the filter and the section', async ({ visit }) => {
    const { page } = await visit('admin', PAGE, { expect_status: 200 })
    const path = () => { const url = new URL(page.url()); return url.pathname + url.search }
    await page.locator('.membership-queue a', { hasText: 'Vessa Korder' }).first().click()
    const review = page.locator('#membership-review-requests')
    await review.getByRole('heading', { name: 'Vessa Korder' }).waitFor()
    await review.getByRole('tab', { name: /Background/ }).click()
    await page.waitForFunction(() => location.search.includes('section=back'))
    const shared = path()
    assert.match(shared, /m=\d+/)
    await page.getByRole('tab', { name: /^Members/ }).click()
    await page.waitForFunction(() => location.search.includes('tab=members'))

    // A reload, or the link sent to another chief, opens the same view: the
    // server renders it, so no other tab shows first.
    const again = await visit('admin', shared, { expect_status: 200 })
    assert.equal(await again.page.locator('#membership-panel-members').isHidden(), true)
    const open = again.page.locator('#membership-review-requests')
    await open.getByRole('heading', { name: 'Vessa Korder' }).waitFor()
    assert.match(await open.locator('[role="tab"][aria-selected="true"]').innerText(), /Background/i)

    // A tab named the old way (#audit) still opens.
    const legacy = await visit('admin', `${PAGE}#audit`, { expect_status: 200 })
    await legacy.page.waitForFunction(() => location.search.includes('tab=audit'))
    assert.equal(await legacy.page.locator('#membership-panel-audit').isVisible(), true)
})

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

for (const width of ['desktop', 'phone']) {
    test(`Mark inactive asks in red, and Cancel keeps the member @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', `${PAGE}?tab=members`, { width, expect_status: 200 })
        const open = page.locator('#membership-review-members').getByRole('button', { name: 'Mark inactive' })
        if (width === 'phone' && !(await open.isVisible()))
            await page.locator('#membership-panel-members .membership-queue a').first().click()
        await open.click()
        const dialog = page.getByRole('dialog').filter({ hasText: 'shows under Inactive' })
        const accept = dialog.getByRole('button', { name: 'Mark inactive', exact: true })
        await accept.waitFor()
        assert.equal(await accept.getAttribute('data-danger'), 'true')
        assert.match(await accept.getAttribute('style'), /--fleet-red/)
        await dialog.getByRole('button', { name: 'Cancel', exact: true }).click()
        await accept.waitFor({ state: 'hidden' })
        await open.waitFor()
    })
}

test('a decline with a wait reaches the pilot', async ({ visit }) => {
    const { page } = await visit('admin', PAGE, { expect_status: 200 })
    const review = page.locator('#membership-review-requests')
    await review.getByRole('heading', { name: 'Teo Harrowind' }).waitFor()
    // The chief narrows to Unqualified (the URL has no ?tab= yet); the decision keeps it.
    await page.getByRole('radio', { name: /Unqualified/ }).first().check()
    await page.waitForFunction(() => location.search.includes('filter=unqualified'))
    await review.getByRole('button', { name: 'Deny' }).click()
    const dialog = page.getByRole('dialog').filter({ hasText: 'Deny Teo Harrowind' })
    await dialog.getByText('14 days').click()
    // The reason the chief picks fills the message (the Discord DM).
    assert.match(await dialog.locator('textarea').inputValue(), /Move a Naglfar to staging/)
    assert.match(await dialog.innerText(), /can apply again from /)
    // The decision swaps in place: no reload, same chip, and the URL says so.
    let reloaded = false
    page.on('load', () => { reloaded = true })
    await dialog.getByRole('button', { name: 'Deny', exact: true }).click()
    await page.getByRole('status').filter({ hasText: 'Declined.' }).waitFor()
    assert.equal(reloaded, false, 'the decision reloaded the page')
    assert.equal(await page.locator('#membership-panel-requests [data-queue-row]').count(), 2)
    assert.equal(await page.getByRole('radio', { name: /Unqualified/ }).first().isChecked(), true)
    // He was the only unqualified request, so no one opens.
    assert.match(page.url(), /\?tab=requests&filter=unqualified$/)
    // Picking All opens the next request.
    await page.getByRole('radio', { name: /^All/ }).first().check()
    await review.locator('h2').filter({ hasNotText: 'Teo Harrowind' }).waitFor()
    await page.waitForFunction(() => { const q = new URLSearchParams(location.search); return q.get("filter") === "all" && /^\d+$/.test(q.get("m") ?? "") })
    assert.equal(await page.getByRole('dialog').count(), 0)

    const pilot = await visit('applicant', GROUP, { expect_status: 200 })
    const declined = pilot.page.locator('.tribe-group-declined')
    await declined.waitFor()
    assert.match(await declined.innerText(), /Test Pilot declined your application/)
    assert.match(await declined.innerText(), /Move a Naglfar to staging and apply again/)
    assert.equal(await pilot.page.getByRole('button', { name: /^Apply from / }).isDisabled(), true)
})
