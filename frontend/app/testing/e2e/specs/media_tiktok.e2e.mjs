// TikTok clips on the media approvals page: a waiting clip offers Send to
// TikTok drafts, and a clip in the drafts shows its caption to copy and
// takes the post's link (seeded by seed_media in seed_e2e: one waiting
// clip and two drafts).

import { assert, test } from '../harness.mjs'

test('a superuser marks a TikTok draft as posted', async ({ visit }) => {
    const { page } = await visit('admin', '/media/approvals/', { expect_status: 200 })
    const main = page.locator('main')
    await main.getByRole('button', { name: 'Send to TikTok drafts' }).waitFor()
    await main.getByLabel('TikTok caption').first().waitFor()

    const caption = main.getByLabel('Caption to paste in TikTok').first()
    assert.match(await caption.inputValue(), /Slasher kites a Punisher/)
    await main.getByRole('button', { name: 'Copy caption' }).first().waitFor()

    const mark = main.getByRole('button', { name: 'Mark as posted' })
    const before = await mark.count()
    await main.getByLabel('TikTok post link').first().fill('https://www.tiktok.com/@minmatarfleet/video/7300000000000000001')
    await mark.first().click()
    await main.getByText('Marked as posted. The submitter was told.').waitFor()
    assert.equal(await mark.count(), before - 1)
})

test('the submit page has a TikTok clip tab', async ({ visit }) => {
    const { page } = await visit('admin', '/media/submit/?kind=clip', { expect_status: 200 })
    await page.getByRole('link', { name: 'TikTok clip' }).waitFor()
})

test('the TikTok draft card fits a phone', async ({ visit }) => {
    const { page } = await visit('admin', '/media/approvals/', { width: 'phone', expect_status: 200 })
    await page.getByRole('button', { name: 'Mark as posted' }).first().waitFor()
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    assert.ok(overflow <= 1, `the page scrolls sideways by ${overflow}px`)
})
