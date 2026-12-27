import { assert, test } from '../harness.mjs'

// Seeded by backend/app/management/commands/_scouting.py. ESI isn't there, so
// a pasted Local is counted but not sorted into sides.
const NOTHING_ASKED = '/fleets/upcoming/3795/#scouting'
const REPORTED = '/fleets/upcoming/3796/#scouting'

const SDE = { needs_sde: true }

const scouting = (page) => page.locator('#fleet-scouting-board')

/** The tab loads once it is on the screen. */
const open_scouting = (page) => page.locator('#fleet-panel-scouting').scrollIntoViewIfNeeded()

/** For the pull request: `E2E_SHOTS=/tmp/shots`. */
const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) {
        await page.waitForTimeout(600)
        await page.screenshot({ path: `${process.env.E2E_SHOTS}/scouting-${name}.png`, animations: 'disabled', fullPage: true })
    }
}

const assert_no_sideways_scroll = async (page) => {
    const [content, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth])
    assert.ok(content <= screen, `the page is ${content}px wide on a ${screen}px screen`)
}

test('Scouting: the FC asks, Recon takes it and pastes Local, the FC reads it', async ({ visit }) => {
    const { page: fc } = await visit('fc', NOTHING_ASKED, { width: 'desktop' })
    await open_scouting(fc)
    await scouting(fc).getByRole('heading', { name: 'What should Recon watch?' }).waitFor()
    await scouting(fc).getByText('Recon has no Discord channel. Tell them yourself.').waitFor()
    await scouting(fc).getByText('Where you form up').click()
    const other = scouting(fc).getByLabel('Another location or group')
    await other.fill('Augga')
    await shot(fc, 'ask')
    await scouting(fc).getByRole('button', { name: 'Ask Recon' }).click()
    // Refused: what was ticked and typed is still there.
    await scouting(fc).getByRole('alert').filter({ hasText: 'Augga' }).waitFor()
    assert.equal(await scouting(fc).getByRole('checkbox', { name: /Amamake/ }).isChecked(), true)
    await other.fill('Auga')
    await scouting(fc).getByRole('button', { name: 'Ask Recon' }).click()
    await scouting(fc).getByRole('heading', { name: '2 without a scout' }).waitFor()
    await shot(fc, 'asked')

    const { page: scout } = await visit('scout', NOTHING_ASKED, { width: 'phone' })
    await open_scouting(scout)
    await scouting(scout).getByRole('button', { name: 'Take Amamake' }).click()
    const form = scouting(scout).getByRole('form', { name: 'Report on Amamake' })
    await form.waitFor()
    await shot(scout, 'phone-report')
    await form.getByRole('button', { name: 'Send to the FC' }).click()
    await form.getByRole('alert').filter({ hasText: 'Paste Local first.' }).waitFor()
    await form.getByLabel('Paste Local').fill('Rurik Holt\nTovi Karsk\nArda Vell')
    await form.getByLabel('Anything else the FC should know').fill('All in a safe')
    await form.getByRole('button', { name: 'Send to the FC' }).click()
    await scouting(scout).getByRole('button', { name: 'Send an update' }).waitFor()
    await assert_no_sideways_scroll(scout)

    await fc.reload()
    await open_scouting(fc)
    const card = scouting(fc).getByRole('article', { name: 'Amamake' })
    await card.getByText('in Local', { exact: true }).waitFor()
    await card.getByText('All in a safe').waitFor()
    await scouting(fc).getByRole('button', { name: 'Stop asking for Auga' }).click()
    await scouting(fc).getByRole('button', { name: 'Stop asking for Auga' }).waitFor({ state: 'detached' })
}, SDE)

for (const width of ['desktop', 'phone']) {
    test(`Scouting: the FC reads what Recon found (${width})`, async ({ visit }) => {
        const { page } = await visit('fc', REPORTED, { width })
        await open_scouting(page)
        const card = scouting(page).getByRole('article', { name: 'Siseide' })
        await card.getByText('of 58 in Local').waitFor()
        await card.getByText('Most of them are docked in the Fortizar.').waitFor()
        await shot(page, `read-${width}`)
        await assert_no_sideways_scroll(page)
        // No badge on any tab.
        if (width === 'desktop') await page.getByRole('tab', { name: 'Checklist', exact: true }).waitFor()

        await card.getByRole('button', { name: 'See all 58 pilots' }).click()
        const dialog = page.locator('#modal-description')
        await dialog.getByText('Fraternity. pilot 1', { exact: true }).waitFor()
        await shot(page, `everyone-${width}`)
    }, SDE)
}

test('Scouting: new reports show by themselves, but never over an open form', async ({ visit }) => {
    const { page } = await visit('fc', REPORTED, { width: 'desktop' })
    // The tab is on the screen at once: load it again so its minute is counted on this clock.
    await page.clock.install()
    await page.reload()
    await open_scouting(page)
    await scouting(page).getByRole('button', { name: 'Ask for more' }).waitFor()
    const refreshed = page.waitForResponse(/fleet_scouting_component/)
    await page.clock.runFor(61_000)
    await refreshed

    await scouting(page).getByRole('button', { name: 'Ask for more' }).click()
    await scouting(page).getByLabel('Another location or group').fill('Dal')
    let asked = 0
    page.on('request', (request) => { if (request.url().includes('fleet_scouting_component')) asked += 1 })
    await page.clock.runFor(130_000)
    assert.equal(asked, 0)
}, SDE)

test('Scouting: a pilot who is neither FC nor Recon has no tab', async ({ visit }) => {
    const { page } = await visit('member', '/fleets/upcoming/3796/', { width: 'desktop' })
    await page.getByRole('tab', { name: 'Overview' }).waitFor()
    assert.equal(await page.getByRole('tab', { name: 'Scouting' }).count(), 0)
}, SDE)

test('Scouting: the old tasks page leads to the fleets', async ({ visit }) => {
    const { page } = await visit('scout', '/intel/tasks/', { width: 'desktop' })
    assert.equal(new URL(page.url()).pathname, '/fleets/upcoming/')
}, SDE)
