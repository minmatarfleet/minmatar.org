// A fleet's Invites tab (#4201): who could fill each seat, the picks and the
// send, on fleets 4201 and 4202 of backend/app/management/commands/_fleet_seats.py.

import { assert, test } from '../harness.mjs'

const TAB = '/fleets/upcoming/4201#invites'
const NO_SEATS = '/fleets/upcoming/4202#invites'
const shots = process.env.E2E_SHOTS ?? '/tmp'

const open_tab = async (page) => {
    await page.locator('#fleet-invites').waitFor()
    await page.locator('[data-seat-pilot]').first().waitFor({ state: 'attached' })
}
const picked = (page) => page.locator('[data-seat-pilot].is-picked')
const bar = (page) => page.locator('.seat-bar')

// The phone first, without sending: a pilot gets one invite a week.
for (const width of ['phone', 'desktop']) {
    test(`picks for two ships go out in one send @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', TAB, { width, expect_status: 200 })
        await open_tab(page)
        const card = (name) => page.locator('[data-seat-card]').filter({ hasText: name })

        // The card that misses the most is open, the most likely pilot first, nothing ticked.
        assert.match(await card('Battleship').getAttribute('class'), /is-open/)
        const rows = page.locator('[data-seat-pilot]:visible')
        assert.equal(await rows.count(), 20)
        assert.match(await rows.first().innerText(), /Seat Flyer 01[\s\S]*9 in 10/)
        assert.equal(await picked(page).count(), 0)
        await page.screenshot({ path: `${shots}/fleet-seats-list-${width}.png` })

        // The rest, with who can't be invited last and why.
        await page.getByRole('button', { name: /^Show \d+ more$/ }).click()
        assert.ok(await rows.count() >= 30)
        const last = await rows.evaluateAll((all) => all.slice(-2).map((row) => row.dataset.blocked).sort())
        assert.deepEqual(last, ['Fleet invites off', 'Signed up'])

        await page.getByRole('button', { name: /^(Best )?10$/ }).click()
        assert.equal(await picked(page).count(), 10)
        await bar(page).getByText('10 picked').waitFor()
        assert.match(await bar(page).innerText(), /About \d+ will come, 17 needed/)

        // Another ship: its picks join, and a pilot picked for the first is taken.
        const open_seat = async (name) => {
            await card(name).getByRole('button', { name, exact: true }).click()
            const seat = await card(name).getAttribute('data-seat-card')
            const pilot = page.locator(`[data-seat-pilot][data-seat="${seat}"]`, { hasText: 'Seat Flyer 01' })
            await pilot.waitFor()
            return pilot
        }
        const taken = await open_seat('Interdictor')
        assert.match(await taken.innerText(), /Picked for Battleship/)
        assert.equal(await taken.locator('input').isDisabled(), true)
        // The tick box itself, once: not the row under it too.
        await (await open_seat('Battleship')).locator('.seat-pilots__box').click()
        await (await open_seat('Interdictor')).click()
        await bar(page).getByText('9 Battleship, 1 Interdictor').waitFor()
        await page.screenshot({ path: `${shots}/fleet-seats-picked-${width}.png` })

        await bar(page).getByRole('button', { name: 'Invite 10' }).click()
        const dialog = page.getByRole('dialog').filter({ hasText: 'Invite 10 pilots' })
        await dialog.getByText('9 for Battleship').waitFor()
        await dialog.getByText('1 for Interdictor').waitFor()
        await dialog.getByLabel('Note').fill('Bring a spare ship if you have one.')
        await page.waitForTimeout(400)
        await page.screenshot({ path: `${shots}/fleet-seats-send-${width}.png` })
        if (width === 'phone') {
            const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
            assert.ok(wide <= 0, `the page is ${wide}px too wide`)
            return
        }
        await dialog.getByRole('button', { name: 'Send 10 invites' }).click()

        await page.getByText('10 invited', { exact: true }).waitFor()
        await page.locator('[data-invite]').first().waitFor()
        assert.equal(await page.locator('[data-invite]').count(), 10)
        await page.screenshot({ path: `${shots}/fleet-seats-invited-desktop.png` })

        const { page: phone } = await visit('admin', TAB, { width: 'phone', expect_status: 200 })
        await phone.getByRole('button', { name: /^Invited/ }).click()
        await phone.locator('[data-invite]:visible').first().waitFor()
        await phone.screenshot({ path: `${shots}/fleet-seats-invited-phone.png` })
        const wide = await phone.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
        assert.ok(wide <= 0, `the page is ${wide}px too wide`)
    }, { needs_sde: true })
}

test('picks stay when a seat is edited, and a search and Ship in narrow the list', async ({ visit }) => {
    const { page } = await visit('admin', TAB, { expect_status: 200 })
    await open_tab(page)
    await page.locator('.seat-pilots__search input:visible').fill('flyer 2')
    const names = await page.locator('[data-seat-pilot]:visible').evaluateAll((rows) => rows.map((row) => row.dataset.name))
    assert.ok(names.length > 0 && names.every((name) => name.includes('Flyer 2')), names.join())
    await page.locator('[data-seat-pilot]:visible').first().click()
    await page.locator('.seat-pilots__search input:visible').fill('')
    await page.getByRole('button', { name: /^Ship in/ }).click()
    assert.ok(await page.locator('[data-seat-pilot]:visible').evaluateAll((rows) => rows.every((row) => 'formup' in row.dataset)))
    await page.getByRole('button', { name: 'Likely to come' }).click()
    await page.getByText('How often pilots came').waitFor()
    await page.waitForTimeout(400)
    await page.screenshot({ path: `${shots}/fleet-seats-help.png` })
    await page.keyboard.press('Escape')

    await page.getByRole('button', { name: 'Edit Logistics' }).click()
    const form = page.locator('.seat-edit:visible')
    await form.getByLabel('How many').fill('7')
    await page.waitForTimeout(400)
    await page.screenshot({ path: `${shots}/fleet-seats-edit.png` })
    await form.getByRole('button', { name: 'Save' }).click()
    await page.getByText('Seats saved', { exact: true }).waitFor()
    await page.locator('[data-seat-card]').filter({ hasText: 'Logistics' }).getByText('0 of 7').waitFor()
    await bar(page).getByText('1 picked').waitFor()
}, { needs_sde: true })

for (const width of ['desktop', 'phone']) {
    test(`a fleet without seats asks what it needs @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', NO_SEATS, { width, expect_status: 200 })
        await page.getByRole('heading', { name: 'What ships do you need?' }).waitFor()
        await page.screenshot({ path: `${shots}/fleet-seats-start-${width}.png` })
        await page.getByRole('button', { name: 'Invite others' }).click()
        const dialog = page.getByRole('dialog').filter({ hasText: 'Select names' })
        await dialog.getByText("You're invited: Sunday roam").waitFor()
        await page.waitForTimeout(400)
        await page.screenshot({ path: `${shots}/fleet-seats-others-${width}.png` })
    }, { needs_sde: true })
}
