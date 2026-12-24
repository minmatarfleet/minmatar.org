import { assert, test } from '../harness.mjs'

// The Ship Reimbursement page (#3862). Seeded by
// backend/app/management/commands/_srp_losses.py: a claim on six ships by six
// pilots, the Eos longer ago than 90 days.

/** For the pull request: `E2E_SHOTS=/tmp/shots`. */
const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) {
        await page.waitForTimeout(600)
        await page.screenshot({ path: `${process.env.E2E_SHOTS}/srp-page-${name}.png`, animations: 'disabled' })
    }
}

const assert_no_sideways_scroll = async (page) => {
    const extra = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    assert.ok(extra <= 1, `the page scrolls sideways by ${extra}px`)
}

const card = (page, name) => page.getByRole('article').filter({ has: page.getByRole('heading', { name, exact: true }) })

test('SRP page: a card for each fleet role, for 90 days or all time', async ({ visit }) => {
    const { page } = await visit('member', '/ships/srp/', { width: 'desktop' })
    const support = card(page, 'Fleet Support')
    await support.getByText(/^Covers about \d+% of a fitted ship$/).waitFor()
    await support.getByText('475M').locator('visible=true').first().waitFor()
    await assert_no_sideways_scroll(page)
    await shot(page, 'overview')

    assert.equal(await support.getByText('Slasher').count(), 0)
    assert.equal(await support.getByRole('listitem').locator('visible=true').count(), 4)
    await support.getByRole('button', { name: 'Show all 5 ships' }).click()
    await support.getByRole('listitem').nth(4).waitFor()
    assert.equal(await support.getByRole('listitem').locator('visible=true').count(), 5)

    // The Eos was approved 200 days ago.
    await page.getByText('All time', { exact: true }).click()
    await shot(page, 'overview-all-time')
    await support.getByText('1.02B', { exact: true }).locator('visible=true').waitFor()
})

test('SRP page on a phone: the first role is open, the others open on a tap', async ({ visit }) => {
    const { page } = await visit('member', '/ships/srp/', { width: 'phone' })
    await card(page, 'Damage').getByText('Tempest Fleet Issue').waitFor()
    const logistics = card(page, 'Remote Repair')
    await logistics.getByText('Guardian').waitFor({ state: 'hidden' })
    await shot(page, 'overview-phone')
    await logistics.getByRole('button', { name: 'Remote Repair' }).click()
    await logistics.getByText('Guardian').waitFor()
    await page.getByRole('link', { name: 'Buy PLEX or game time', exact: true }).waitFor()
    await assert_no_sideways_scroll(page)
})

test('SRP page: Your losses starts with what SRP paid you beside the average', async ({ visit }) => {
    for (const width of ['desktop', 'phone']) {
        const { page } = await visit('member', '/ships/srp/', { width })
        await page.getByRole('link', { name: 'Your losses', exact: true }).click()
        await page.waitForURL('**/ships/srp/losses/')
        await page.getByText('Average', { exact: true }).locator('visible=true').waitFor()
        await page.locator('#srp-losses').getByText('Damnation').waitFor()
        await assert_no_sideways_scroll(page)
        await shot(page, `losses-${width}`)
    }
})

test('SRP page: the old Killmails address opens the Queue', async ({ visit }) => {
    for (const width of ['desktop', 'phone']) {
        const { page } = await visit('member', '/ships/srp/killmails/', { width })
        await page.waitForURL('**/ships/srp/queue/')
        await page.getByLabel('Ship Reimbursement pages').getByRole('link', { name: 'Queue', exact: true }).waitFor()
        assert.equal(await page.getByRole('link', { name: 'SRP amounts' }).count(), 0, 'only SRP managers get the gear')
        await assert_no_sideways_scroll(page)
        await shot(page, `queue-${width}`)
    }
})

test('SRP page: the bar at the bottom copies our code', async ({ visit }) => {
    const { page } = await visit('member', '/ships/srp/', { width: 'desktop' })
    await page.evaluate(() => { navigator.clipboard.writeText = async (text) => { window.copied = text } })
    await page.getByRole('button', { name: 'Copy code MINMATAR' }).click()
    await page.waitForFunction(() => window.copied === 'MINMATAR')
    await page.getByRole('link', { name: 'Buy PLEX or game time to support SRP' }).waitFor()
})

test('SRP amounts: a manager moves a ship to another fleet role', async ({ visit }) => {
    const { page } = await visit('admin', '/ships/srp/', { width: 'desktop' })
    await page.getByRole('link', { name: 'SRP amounts' }).click()
    await page.waitForURL('**/ships/srp/programs/')
    const role = page.getByRole('combobox', { name: /Guardian/ })
    await role.waitFor()
    assert.equal(await role.inputValue(), 'remote-repair')
    await shot(page, 'amounts')
    await role.selectOption('capacitor-warfare')
    await page.getByRole('button', { name: /^Save/ }).click()
    await page.waitForFunction(() => document.querySelector('#srp-grid option[value="capacitor-warfare"][selected]'))
    assert.equal(await page.getByRole('button', { name: 'Copy code MINMATAR' }).count(), 0)

    const { page: overview } = await visit('member', '/ships/srp/', { width: 'desktop' })
    await card(overview, 'Capacitor Warfare').getByText('Guardian').waitFor()

    const { page: phone } = await visit('admin', '/ships/srp/programs/', { width: 'phone' })
    await assert_no_sideways_scroll(phone)
    await shot(phone, 'amounts-phone')
})
