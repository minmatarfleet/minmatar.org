// Inviting members to a tribe group (#4198), on the seeded Capitals / Dreads
// group as the admin, its chief. The seed (_tribe_invites.py) has one invite
// that arrived, one whose DM was refused and one declined. Every pilot is
// invented. Each test takes back the invites it sends.

import { assert, test } from '../harness.mjs'

const GROUP = '/alliance/tribes/901/950/'
const PAGE = `${GROUP}members/`
const PARTIAL = '/partials/tribe_group_invitations_component/?tribe_id=901&group_id=950'
const CANDIDATES = '/partials/tribe_invitation_candidates_component/?tribe_id=901&group_id=950&group_name=Dreads'
const HTMX = { 'HX-Request': 'true' }
const shot = (page, name) => page.screenshot({ path: `${process.env.E2E_SHOTS ?? '/tmp'}/${name}.png` })

const popup = (page) => page.getByRole('dialog').filter({ has: page.locator('#invite-search-950') })
const search = (page) => page.locator('#invite-search-950')
const picks = (page) => popup(page).getByRole('list', { name: 'Picked pilots' }).getByRole('listitem')
const toast = (page) => page.locator('.toasts__toast')
const open_popup = async (page) => {
    await page.getByRole('button', { name: 'Invite members' }).filter({ visible: true }).first().click()
    await search(page).waitFor()
}
const pick = async (page, name) => {
    await search(page).fill(name)
    await popup(page).getByRole('button', { name: `Pick ${name}` }).click()
}
const send_button = (page, name) => popup(page).getByRole('button', { name, exact: true })

/** Withdraws the waiting invites of these pilots. */
async function take_back(page, names) {
    const html = await (await page.request.get(`${PAGE}?tab=members&filter=invited`)).text()
    for (const name of names) {
        const id = html.match(new RegExp(`data-queue-row="-(\\d+)"(?:(?!data-queue-row)[\\s\\S])*?${name}`))?.[1]
        if (id) await page.request.delete(`${PARTIAL}&invitation_id=${id}`, { headers: HTMX })
    }
}

for (const width of ['desktop', 'phone']) {
    test(`inviting: opens empty, counts the picks, and a toast confirms it @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', GROUP, { width, expect_status: 200 })
        await open_popup(page)
        await page.waitForTimeout(400)
        await shot(page, `invite-empty-${width}`)
        assert.equal(await send_button(page, 'Invite members').isDisabled(), true)
        await search(page).fill('Pilot')
        await popup(page).getByText('Already invited').first().waitFor()
        await shot(page, `invite-search-${width}`)

        // Picking clears the search and adds a row; closing empties it.
        await pick(page, 'Hangar 1 Pilot')
        await picks(page).first().waitFor()
        assert.equal(await search(page).inputValue(), '')
        await popup(page).getByRole('button', { name: 'Add a note' }).click()
        await page.locator('#invite-note-950').fill('Come fly with us.')
        await popup(page).getByRole('button', { name: 'Close' }).filter({ visible: true }).first().click()
        await search(page).waitFor({ state: 'hidden' })
        await open_popup(page)
        assert.equal(await picks(page).count(), 0)
        assert.equal(await page.locator('#invite-note-950').inputValue(), '')

        await pick(page, 'Hangar 1 Pilot')
        await pick(page, 'Hangar 2 Pilot')
        await send_button(page, 'Invite 2 members').waitFor()
        await shot(page, `invite-picked-${width}`)
        await send_button(page, 'Invite 2 members').click()
        await toast(page).getByText('2 invited').waitFor()
        await search(page).waitFor({ state: 'hidden' })
        await page.waitForTimeout(400)
        await shot(page, `invite-sent-${width}`)
        const box = await toast(page).boundingBox()
        const { width: wide, height: high } = page.viewportSize()
        const menu = width === 'desktop' ? 48 : 0
        assert.ok(Math.abs(box.x + box.width / 2 - (menu + wide) / 2) < 2, 'the toast is in the middle, past the menu')
        assert.ok(box.y + box.height < high, 'the toast is on the screen')

        // The Members tab shows them without a reload.
        await page.evaluate(() => { location.hash = 'members' })
        const invited = page.locator('#tribe-group-invited')
        await invited.getByText('Hangar 1 Pilot').waitFor()
        assert.match(await invited.innerText(), /DM not delivered/)
        await invited.scrollIntoViewIfNeeded()
        await shot(page, `invite-members-tab-${width}`)
        await take_back(page, ['Hangar 1 Pilot', 'Hangar 2 Pilot'])
    })

    test(`the membership page lists invites, and withdrawing one says so @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', `${PAGE}?tab=invitations`, { width, expect_status: 200 })
        // The old link opens the filter that replaced the tab.
        assert.equal(await page.getByRole('tab', { name: /^Invitations/ }).count(), 0)
        const queue = page.locator('#membership-panel-members .membership-queue')
        assert.equal(await queue.getByRole('radio', { name: /Invited/ }).isChecked(), true)
        const rows = queue.locator('[data-queue-row]').filter({ visible: true })
        assert.match(await rows.first().innerText(), /Stasher Pilot\s+DM not delivered/i)
        await queue.getByText('No longer waiting').waitFor()
        assert.match(await rows.last().innerText(), /Keeper Pilot\s+Declined/i)
        const opened = page.locator('#membership-review-members')
        await opened.getByText('Their Discord DMs are closed.').waitFor()
        await shot(page, `invite-undelivered-${width}`)

        await page.context().grantPermissions(['clipboard-read', 'clipboard-write'])
        await opened.getByRole('button', { name: 'Copy invite link' }).click()
        await toast(page).getByText('Link copied').waitFor()
        await toast(page).getByRole('button', { name: 'Close' }).click()
        assert.match(await page.evaluate(() => navigator.clipboard.readText()), /\/alliance\/tribes\/901\/950\/$/)

        await rows.filter({ hasText: 'Doran Kett' }).click()
        await opened.getByText('Delivered', { exact: true }).waitFor()
        assert.match(await opened.innerText(), /You were great last time/)
        await shot(page, `invite-opened-${width}`)
        const row_box = await rows.filter({ hasText: 'Doran Kett' }).boundingBox()
        const open_box = await opened.boundingBox()
        if (width === 'phone') assert.ok(Math.abs(open_box.y - row_box.y - row_box.height) < 4, 'it opens under its row')
        else assert.ok(open_box.x >= row_box.x + row_box.width, 'it opens beside the list')

        // Withdraw a fresh one, so the seeded invites stay.
        await open_popup(page)
        await pick(page, 'Hangar 3 Pilot')
        await send_button(page, 'Invite 1 member').click()
        await toast(page).getByText('1 invited').waitFor()
        const fresh = rows.filter({ hasText: 'Hangar 3 Pilot' }).first()
        await fresh.click()
        const id = Math.abs(Number(await fresh.getAttribute('data-queue-row')))
        await opened.locator(`[hx-delete*="invitation_id=${id}"]`).first().waitFor()
        await opened.getByRole('button', { name: 'Withdraw' }).click()
        await page.waitForTimeout(400)
        assert.equal(await toast(page).count(), 0, 'the last toast does not stand over the question')
        await shot(page, `invite-withdraw-${width}`)
        await page.getByRole('button', { name: 'Withdraw invite' }).filter({ visible: true }).click()
        await toast(page).getByText('Hangar 3 Pilot’s invite withdrawn').waitFor()
        await rows.filter({ hasText: /Hangar 3 Pilot\s+Withdrawn/i }).first().waitFor()
        await shot(page, `invite-withdrawn-${width}`)
    })
}

test('a pilot who can no longer be invited keeps the pop-up open, and the others go', async ({ visit }) => {
    const { page } = await visit('admin', GROUP, { expect_status: 200 })
    await open_popup(page)
    await pick(page, 'Hangar 4 Pilot')
    await pick(page, 'Hangar 5 Pilot')
    // Another chief invites one of them meanwhile.
    const found = await (await page.request.get(`${CANDIDATES}&q=Hangar 4`, { headers: HTMX })).text()
    const user_id = found.match(/user_id(?:&quot;|&#34;|"):(\d+)/)?.[1]
    assert.ok(user_id, 'the search answers with the pilot')
    await page.request.post(PARTIAL, { headers: HTMX, form: { user_ids: user_id, note: '' } })

    await send_button(page, 'Invite 2 members').click()
    await picks(page).filter({ hasText: 'Already invited' }).waitFor()
    assert.equal(await picks(page).count(), 2)
    assert.equal(await toast(page).count(), 0)
    await shot(page, 'invite-blocked-desktop')
    await send_button(page, 'Invite 1 member').click()
    await toast(page).getByText('1 invited').waitFor()
    await take_back(page, ['Hangar 4 Pilot', 'Hangar 5 Pilot'])
})

test('ten pilots at a time, with the button in view at 1280 by 700', async ({ visit }) => {
    const { page } = await visit('admin', GROUP, { expect_status: 200 })
    await page.setViewportSize({ width: 1280, height: 700 })
    await open_popup(page)
    const names = ['Hangar 1 Pilot', 'Hangar 2 Pilot', 'Hangar 3 Pilot', 'Hangar 4 Pilot', 'Hangar 5 Pilot', 'Hoarder Pilot', 'Fleet Commander', 'Halla Brenn', 'Recon Pilot', 'Test Pilot']
    for (const name of names) await pick(page, name)
    await popup(page).getByText('You can invite 10 at a time.').waitFor()
    assert.equal(await search(page).isVisible(), false)
    const box = await send_button(page, 'Invite 10 members').boundingBox()
    assert.ok(box.y + box.height <= 700, 'the button is in view')
    await shot(page, 'invite-ten-desktop')
    await popup(page).getByRole('button', { name: 'Remove Test Pilot' }).click()
    await search(page).waitFor()
    await page.waitForFunction(() => document.activeElement?.id === 'invite-search-950')
})

test('a send that fails keeps the picks and says so in the pop-up', async ({ visit, allow }) => {
    allow(/tribe_group_invitations_component|ERR_FAILED|sendError|htmx:afterRequest/)
    const { page } = await visit('admin', GROUP, { expect_status: 200 })
    await open_popup(page)
    await pick(page, 'Hangar 1 Pilot')
    await page.route('**/partials/tribe_group_invitations_component/**', (route) => route.abort())
    await send_button(page, 'Invite 1 member').click()
    await popup(page).getByText('The invites weren’t sent. Try again.').waitFor()
    assert.equal(await picks(page).count(), 1)
    assert.equal(await send_button(page, 'Invite 1 member').isDisabled(), false)
})

test('only people who manage the group see who is invited', async ({ visit }) => {
    const { page } = await visit('member', `${GROUP}#members`, { expect_status: 200 })
    assert.equal(await page.locator('#tribe-group-invited').count(), 0)
    assert.equal(await page.getByText('Stasher Pilot').count(), 0)
})
