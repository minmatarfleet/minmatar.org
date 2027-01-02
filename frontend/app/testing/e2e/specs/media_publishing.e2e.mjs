// The Publishing page (/media/approvals/, #3654), seeded by seed_media in
// seed_e2e: one story to approve (a TikTok clip, an Instagram Reel and a
// Discord #news post),
// and two approved clips in the TikTok drafts on the Out tab.

import { assert, test } from '../harness.mjs'

// Before the send-back test, which empties the queue.
for (const tab of ['approve', 'schedule', 'out']) {
    test(`the ${tab} tab fits a phone`, async ({ visit }) => {
        const { page } = await visit('admin', `/media/approvals/#${tab}`, { width: 'phone', expect_status: 200 })
        await page.locator(`#publishing-panel-${tab} [id^="media-"]`).first().waitFor()
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
        assert.ok(overflow <= 1, `the page scrolls sideways by ${overflow}px`)
    })
}

test('a superuser sends a story back to its agent with a note', async ({ visit }) => {
    // Approving needs linked accounts and storage, which the stack doesn't
    // have; publishing.tests.test_stories covers approve and the schedule.
    const { page } = await visit('admin', '/media/approvals/', { expect_status: 200 })
    const main = page.locator('main')
    await main.getByRole('heading', { name: 'Rifter knife fight in Amamake' }).waitFor()
    await main.getByLabel('TikTok caption').waitFor()
    await main.getByLabel('Discord #news post').waitFor()

    await main.getByLabel('What to change').fill('Cut the first ten seconds.')
    await main.getByRole('button', { name: 'Send back' }).click()
    const dialog = page.getByRole('dialog').filter({ hasText: 'drafts it again' })
    await dialog.getByRole('button', { name: 'Send back' }).click()
    await main.page().getByRole('status').getByText('Story sent back').waitFor()
    await main.getByText('Nothing to approve').waitFor()
})

test('a superuser marks a TikTok draft as posted on the Out tab', async ({ visit }) => {
    const { page } = await visit('admin', '/media/approvals/#out', { expect_status: 200 })
    const main = page.locator('main')
    const caption = main.getByLabel('Caption to paste in TikTok').first()
    await caption.waitFor()
    assert.match(await caption.inputValue(), /Slasher kites a Punisher/)
    await main.getByRole('button', { name: 'Copy caption' }).first().waitFor()

    const mark = main.getByRole('button', { name: 'Mark as posted' })
    const before = await mark.count()
    await main.getByLabel('TikTok post link').first().fill('https://www.tiktok.com/@minmatarfleet/video/7300000000000000001')
    await mark.first().click()
    await main.page().getByRole('status').getByText('Marked as posted').waitFor()
    assert.equal(await mark.count(), before - 1)
})

test('the submit page has a TikTok clip tab', async ({ visit }) => {
    const { page } = await visit('admin', '/media/submit/?kind=clip', { expect_status: 200 })
    await page.getByRole('link', { name: 'TikTok clip' }).waitFor()
})

test('the submit page takes a Short for YouTube, TikTok and Reels', async ({ visit }) => {
    // The stack links no platform, so the form says what is missing.
    const { page } = await visit('admin', '/media/submit/?kind=short', { expect_status: 200 })
    await page.getByRole('link', { name: 'Short', exact: true }).waitFor()
    await page.getByText('Submissions are closed').waitFor()
})
