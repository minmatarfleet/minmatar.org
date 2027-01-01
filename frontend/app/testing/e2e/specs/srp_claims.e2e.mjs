import { assert, test } from '../harness.mjs'

// Seeded by backend/app/management/commands/_srp_losses.py.
const ONE_LOSS = '/fleets/history/3788/'
const THREE_LOSSES = '/fleets/history/3789/'
const EVERY_ANSWER = '/fleets/history/3790/'

const SDE = { needs_sde: true }

const dialog = (page) => page.locator('.modal .dialog')

/** For the pull request: `E2E_SHOTS=/tmp/shots`. */
const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) {
        await page.waitForTimeout(600)
        await page.screenshot({ path: `${process.env.E2E_SHOTS}/srp-claims-${name}.png`, animations: 'disabled' })
    }
}

/** Nothing on the page is wider than the screen. */
const assert_no_sideways_scroll = async (page) => {
    const [content, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth])
    assert.ok(content <= screen, `the page is ${content}px wide on a ${screen}px screen`)
}

test('SRP: a pilot submits their loss from the fleet and is told how to help pay for it', async ({ visit }) => {
    const { page } = await visit('member', ONE_LOSS, { width: 'desktop' })
    await page.getByRole('heading', { name: 'You lost a Guardian' }).waitFor()
    await page.getByText(/This ship is available for reimbursement\. Expires in \d days\./).waitFor()
    await shot(page, 'fleet')

    await page.getByRole('button', { name: 'Submit killmail' }).locator('visible=true').click()
    await dialog(page).getByRole('heading', { name: 'SRP for your Guardian' }).waitFor()
    await dialog(page).getByText('In the fleet when it died').waitFor()
    await dialog(page).getByText('One module is different').waitFor()
    await dialog(page).getByText('Damage Control I', { exact: true }).waitFor()
    await shot(page, 'claim')

    // What happened is required: the browser keeps an empty form.
    const submit = dialog(page).getByRole('button', { name: 'Submit for 300M ISK' })
    await submit.click()
    assert.equal(await dialog(page).getByLabel('What happened?').evaluate((field) => field.matches(':invalid')), true)

    await dialog(page).getByLabel('What happened?').fill('Primary for the first volley.')
    const files = dialog(page).locator('input[type="file"]')
    await files.setInputFiles({ name: 'notes.txt', mimeType: 'text/plain', buffer: Buffer.from('not a log') })
    await dialog(page).getByText('That file isn\'t an EVE combat log.').waitFor()
    await files.setInputFiles({
        name: 'log.txt', mimeType: 'text/plain',
        buffer: Buffer.from('[ 2026.12.01 19:10:02 ] (combat) hit\n[ 2026.12.01 19:48:00 ] (combat) hit\n'),
    })
    await dialog(page).getByText('Combat log, 19:10 to 19:48').waitFor()
    await dialog(page).getByRole('button', { name: 'Remove combat log' }).click()
    await submit.click()

    await dialog(page).getByRole('heading', { name: 'Killmail submitted' }).waitFor()
    await dialog(page).locator('b', { hasText: 'MINMATAR' }).waitFor()
    await shot(page, 'sent')
    // The page behind it changes without a reload.
    await page.locator('#srp-losses').getByText('The SRP team has it.').waitFor({ state: 'attached' })
}, SDE)

test('SRP on a phone: submit is in the bottom bar, and a pilot picks which ship', async ({ visit }) => {
    const { page } = await visit('member', THREE_LOSSES, { width: 'phone' })
    await page.getByRole('heading', { name: 'You lost 3 ships' }).waitFor()
    await assert_no_sideways_scroll(page)
    await shot(page, 'fleet-phone')

    await page.getByRole('button', { name: 'Submit killmail' }).locator('visible=true').click()
    await dialog(page).getByRole('heading', { name: 'Which ship?' }).waitFor()
    await shot(page, 'pick-phone')
    await dialog(page).getByRole('button', { name: /Huginn/ }).click()
    await dialog(page).getByRole('button', { name: 'Submit for 200M ISK' }).waitFor()
    await shot(page, 'claim-phone')
}, SDE)

test('SRP: every loss on the fleet says what became of it', async ({ visit }) => {
    const { page } = await visit('member', EVERY_ANSWER, { width: 'desktop' })
    const losses = page.locator('#srp-losses')
    for (const answer of ['Available for reimbursement.', 'The SRP team has it.', 'Paid', 'Wrong refit for this fleet.', 'SRP doesn\'t cover it.'])
        await losses.getByText(answer).first().waitFor()
    await shot(page, 'answers')

    const { page: phone } = await visit('member', EVERY_ANSWER, { width: 'phone' })
    await phone.locator('#srp-losses').getByRole('button', { name: 'Submit killmail: Damnation' }).waitFor()
    await assert_no_sideways_scroll(phone)
    await shot(phone, 'answers-phone')
}, SDE)

test('SRP: a claim is marked paid, taken back, and never paid from two tabs', async ({ visit }) => {
    const open = async () => {
        const { page } = await visit('admin', `${ONE_LOSS}#srp`, { width: 'phone' })
        await page.locator('#fleet-srp-review').getByRole('button', { name: /Front Coordinator/ }).click()
        return page
    }
    const [ page, old_tab ] = [ await open(), await open() ]
    await dialog(page).getByRole('button', { name: 'Mark as paid' }).click()
    await dialog(page).getByText(/^Paid by /).waitFor()
    await shot(page, 'claim-paid')
    // The dialog stays open to approve it, and the list behind it is up to date.
    await dialog(page).getByRole('button', { name: /^Approve/ }).waitFor()
    await page.locator('#fleet-srp-review').getByText(/ · Paid/).waitFor()
    await dialog(old_tab).getByRole('button', { name: 'Mark as paid' }).click()
    await old_tab.getByText(/Already paid by/).waitFor()

    await dialog(page).getByRole('button', { name: 'Not paid' }).click()
    await dialog(page).getByRole('button', { name: 'Mark as paid' }).waitFor()
}, SDE)

test('SRP: the team reads a claim, approves one and rejects one with a reason', async ({ visit }) => {
    const { page } = await visit('admin', `${ONE_LOSS}#srp`, { width: 'desktop' })
    const claims = page.locator('#fleet-srp-review')
    await claims.getByRole('button', { name: /Fleet Commander/ }).waitFor()
    await shot(page, 'team')

    await claims.getByRole('button', { name: /Fleet Commander/ }).click()
    await dialog(page).getByText('Primary for their first volley. Fell before reps landed.').waitFor()
    await shot(page, 'team-claim')
    await dialog(page).getByRole('button', { name: 'Reject' }).first().click()
    await dialog(page).getByLabel(/reason/i).fill('Wrong refit for this fleet.')
    await shot(page, 'team-reject')
    await dialog(page).getByRole('button', { name: 'Reject' }).locator('visible=true').click()
    // The e2e stack has no EVE sign-in to send the pilot's mail with, and says so.
    const not_told = page.getByRole('alert').filter({ hasText: "Claim rejected, but Fleet Commander wasn't told" })
    await not_told.getByRole('button', { name: 'Close' }).click()
    await claims.getByText('Different fit · Rejected').waitFor()
    await claims.getByRole('button', { name: /Fleet Commander.*Rejected/ }).click()
    await dialog(page).getByText('Wrong refit for this fleet.').waitFor()
    await page.keyboard.press('Escape')

    await claims.getByRole('button', { name: /Tempest Fleet Issue/ }).click()
    await dialog(page).getByRole('button', { name: 'Approve 325M ISK' }).click()
    await claims.getByText(/Approved/).first().waitFor()
}, SDE)

test('SRP on a phone: the team opens a claim', async ({ visit }) => {
    const { page } = await visit('admin', `${ONE_LOSS}#srp`, { width: 'phone' })
    await page.locator('#fleet-srp-review').getByRole('button', { name: /Front Coordinator/ }).click()
    await dialog(page).getByText('Held the gate too long.').waitFor()
    await shot(page, 'team-claim-phone')
    await assert_no_sideways_scroll(page)
}, SDE)
