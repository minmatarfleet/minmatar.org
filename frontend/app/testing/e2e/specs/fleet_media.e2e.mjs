import { assert, test } from '../harness.mjs'

// Seeded by backend/app/management/commands/_fleet_media.py. The stack has no
// storage bucket, so the screenshots test answers for it.
const NOTHING_SHARED = '/fleets/history/3793/'
const SHARED = '/fleets/history/3794/'

const SDE = { needs_sde: true }

const dialog = (page) => page.locator('.modal .dialog')

/** For the pull request: `E2E_SHOTS=/tmp/shots`. */
const shot = async (page, name, fullPage = false) => {
    if (process.env.E2E_SHOTS) {
        await page.waitForTimeout(600)
        await page.screenshot({ path: `${process.env.E2E_SHOTS}/media-${name}.png`, animations: 'disabled', fullPage })
    }
}

/** Nothing on the page is wider than the screen. */
const assert_no_sideways_scroll = async (page) => {
    const [content, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth])
    assert.ok(content <= screen, `the page is ${content}px wide on a ${screen}px screen`)
}

test('Media: a pilot shares a video from the fleet, and the Media tab appears', async ({ visit }) => {
    const { page } = await visit('member', NOTHING_SHARED, { width: 'desktop' })
    const card = page.getByRole('region', { name: 'Share the fight' })
    await card.waitFor()
    assert.equal(await page.getByRole('tab', { name: 'Media' }).count(), 0)
    await shot(page, 'share')

    await card.getByRole('button', { name: /^Video/ }).click()
    await dialog(page).getByRole('heading', { name: 'Share your video' }).waitFor()
    const link = dialog(page).getByLabel('YouTube link')
    await link.fill('https://example.com/watch')
    await dialog(page).getByText('Paste a link to a YouTube video.').waitFor()
    await link.fill('https://youtu.be/k3Fq8Zt1xLw')
    await dialog(page).locator('#fleet-share-check img').waitFor()
    await shot(page, 'video-form')
    await dialog(page).getByRole('button', { name: 'Share video' }).click()

    await page.getByRole('tab', { name: 'Media' }).waitFor()
    await card.getByRole('img', { name: 'Shared' }).waitFor()
    await shot(page, 'video-shared')

    // They can take their own off again.
    await page.getByRole('tab', { name: 'Media' }).click()
    await page.getByRole('heading', { name: '1 video' }).waitFor()
    await page.getByRole('button', { name: /^Play the video from/ }).click()
    assert.equal(await dialog(page).getByRole('button', { name: 'Ask to be muted or removed' }).count(), 0)
    await dialog(page).getByRole('button', { name: 'Remove video' }).click()
    const confirm = page.getByRole('alertdialog').or(page.getByRole('dialog')).filter({ hasText: 'It goes from this fleet\'s page for everyone.' })
    await confirm.waitFor()
    await shot(page, 'remove')
    await confirm.getByRole('button', { name: 'Remove video' }).click()
    await page.getByRole('tab', { name: 'Media' }).waitFor({ state: 'detached' })
}, SDE)

test('Media: screenshots upload in the dialog and can be shared', async ({ visit }) => {
    const { page } = await visit('member', NOTHING_SHARED, { width: 'desktop' })
    let id = 0
    let shared = ''
    await page.route('**/api/fleet_media_upload**', (route) => {
        id++
        return route.fulfill({ status: 201, json: { id, url: `${new URL(page.url()).origin}/bucket/${id}.jpg`, content_type: 'image/jpeg' } })
    })
    await page.route('**/bucket/*.jpg', (route) => route.fulfill({ status: 200, body: '' }))
    await page.route('**/partials/fleet_share_component/**', (route) => {
        if (route.request().method() !== 'POST') return route.continue()
        shared = route.request().postData()
        return route.fulfill({ status: 200, contentType: 'text/html', body: '' })
    })
    await page.goto(`${new URL(page.url()).origin}${NOTHING_SHARED}?share=screenshots`)
    await dialog(page).getByRole('heading', { name: 'Share screenshots' }).waitFor()
    await dialog(page).locator('input[type=file]').setInputFiles(['public/images/srp-cover-990.jpg', 'public/images/combatlog-cover-990.jpg'])
    await dialog(page).getByRole('button', { name: 'Share 2 screenshots' }).waitFor()
    assert.equal(await dialog(page).getByRole('listitem').locator('img').count(), 2)
    await shot(page, 'screenshots')
    await dialog(page).getByRole('button', { name: 'Share 2 screenshots' }).click()
    for (let tries = 0; !shared && tries < 50; tries++) await page.waitForTimeout(100)
    assert.match(shared, /1[\s\S]*2/)
}, SDE)

test('Media: the link from Discord opens the combat log form', async ({ visit }) => {
    const { page } = await visit('fc', `${NOTHING_SHARED}?share=log`, { width: 'desktop' })
    await dialog(page).getByRole('heading', { name: 'Share your combat log' }).waitFor()
    // Loading the page again doesn't open it again.
    assert.equal(new URL(page.url()).search, '')

    const files = dialog(page).locator('input[type="file"]')
    await files.setInputFiles({ name: 'notes.txt', mimeType: 'text/plain', buffer: Buffer.from('not a log') })
    await dialog(page).getByText('notes.txt isn\'t an EVE combat log.').waitFor()
    const log = (name, from) => ({
        name: `${name}.txt`, mimeType: 'text/plain',
        buffer: Buffer.from(`------\n  Gamelog\n  Listener: ${name}\n  Session Started: 2026.12.01 ${from}:00\n------\n[ 2026.12.01 ${from}:02 ] (combat) hit\n[ 2026.12.01 21:14:00 ] (combat) hit\n`),
    })
    await files.setInputFiles([log('Arda Vell', '18:52'), log('Tovi Karsk', '18:55')])
    await dialog(page).getByText('18:52 to 21:14').waitFor()
    await dialog(page).getByRole('button', { name: 'Share 2 logs' }).waitFor()
    await shot(page, 'log-form')
    await dialog(page).getByRole('button', { name: 'Remove Tovi Karsk' }).click()
    await dialog(page).getByRole('button', { name: 'Share 1 log' }).click()

    // It opens on the fleet. This one has no fighting in it.
    await page.waitForURL(/\?log=\d+#combat-log$/)
    await page.locator('#fleet-log').getByText('No fighting in this log').waitFor()
    await page.getByRole('tab', { name: 'Media' }).click()
    await page.getByText(/^1 of \d+ combat logs$/).click()
    await page.locator('#fleet-log').waitFor()
}, SDE)

for (const width of ['desktop', 'phone']) {
    test(`Combat log: a pilot reads their own, a reviewer picks a pilot (#4246) @${width}`, async ({ visit }) => {
        // The member flew logistics: repairs stand where damage done is.
        const { page: own } = await visit('member', `${SHARED}#combat-log`, { width })
        const mine = own.locator('#fleet-log')
        await mine.getByText('Only you, the Fleet Commander and the SRP team can see this').waitFor()
        await mine.getByRole('region', { name: 'Repaired' }).getByText('Bren Hakkar').waitFor()
        assert.equal(await mine.getByText('Damage done').count(), 0)
        assert.equal(await mine.getByRole('group', { name: 'Whose log' }).count(), 0)
        await assert_no_sideways_scroll(own)
        await shot(own, `combat-log-own-${width}`, true)

        const { page } = await visit('admin', `${SHARED}#combat-log`, { width })
        const log = page.locator('#fleet-log')
        const pilots = log.getByRole('group', { name: 'Whose log' }).getByRole('button')
        await pilots.nth(2).waitFor()
        await log.getByRole('region', { name: 'Pilots' }).getByText('Rhea Castell').waitFor()
        await assert_no_sideways_scroll(page)
        await shot(page, `combat-log-admin-${width}`, true)
        await pilots.nth(1).click()
        await log.getByRole('region', { name: 'Repaired' }).waitFor()
        await log.getByText('Only the pilot, the Fleet Commander and the SRP team can see this').waitFor()
    }, SDE)
}

test('Media: anyone in a video can ask to be muted or removed, once', async ({ visit }) => {
    const { page } = await visit('member', `${SHARED}#media`, { width: 'desktop' })
    await page.getByRole('heading', { name: '7 videos' }).waitFor()
    const videos = page.getByRole('button', { name: /^Play the video from/ })
    assert.equal(await videos.locator('visible=true').count(), 6)
    await page.getByRole('button', { name: 'Show all' }).click()
    await videos.nth(6).waitFor()
    assert.equal(await videos.locator('visible=true').count(), 7)
    await shot(page, 'tab', true)

    await videos.first().click()
    await dialog(page).locator('lite-youtube').waitFor()
    assert.equal(await dialog(page).getByRole('button', { name: 'Remove video' }).count(), 0)
    await shot(page, 'watch')
    await dialog(page).getByRole('button', { name: 'Ask to be muted or removed' }).click()
    await dialog(page).getByLabel('What to change (optional)').fill('Mute 19:32 to 19:40.')
    await shot(page, 'ask')
    await dialog(page).getByRole('button', { name: 'Ask', exact: true }).click()
    await dialog(page).getByText('You asked to be muted or removed.').waitFor()

    await page.reload()
    await videos.first().click()
    await dialog(page).getByText('You asked to be muted or removed.').waitFor()
    assert.equal(await dialog(page).getByRole('button', { name: 'Ask to be muted or removed' }).count(), 0)
}, SDE)

test('Media: on a phone the card and the tab fit the screen', async ({ visit }) => {
    const { page } = await visit('fc', SHARED, { width: 'phone' })
    await page.getByRole('region', { name: 'Share the fight' }).waitFor()
    await assert_no_sideways_scroll(page)
    await shot(page, 'phone')
    await page.getByRole('tab', { name: 'Media' }).click()
    await page.getByRole('heading', { name: '7 videos' }).waitFor()
    assert.equal(await page.getByRole('button', { name: /^Play the video from/ }).locator('visible=true').count(), 3)
    await assert_no_sideways_scroll(page)
    await shot(page, 'phone-tab', true)
}, SDE)

for (const width of ['desktop', 'phone']) {
    test(`Media: before the fleet, what to capture and how (${width})`, async ({ visit }) => {
        const { page } = await visit('member', '/fleets/upcoming/124/', { width })
        const card = page.getByRole('region', { name: 'Capture the fight' })
        await card.getByText('Fleet comms may be recorded and posted publicly.').waitFor()
        await assert_no_sideways_scroll(page)
        await shot(page, `capture-${width}`)

        await card.getByRole('button', { name: /^Screenshots/ }).click()
        await dialog(page).getByRole('heading', { name: 'Take a screenshot' }).waitFor()
        await dialog(page).getByText('Hide the interface').waitFor()
        await shot(page, `how-${width}`)
        await page.keyboard.press('Escape')

        await card.getByRole('link', { name: /^Video/ }).click()
        await page.getByRole('heading', { name: 'Record a Fight' }).waitFor()
        await page.getByText('12,000 Kbps').waitFor()
        await assert_no_sideways_scroll(page)
        await shot(page, `guide-${width}`, true)
    }, SDE)
}

test('Media: the voice page says comms may be recorded before you connect', async ({ visit }) => {
    const { page } = await visit('anonymous', '/voice/', { width: 'desktop' })
    await page.getByText('Fleet comms may be recorded and posted publicly.').waitFor()
    await shot(page, 'voice')
})
