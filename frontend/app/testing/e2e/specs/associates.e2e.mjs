// Associates and Bring your corporation (#3791).
// Data: backend/app/management/commands/_associates.py. The checks read EVE,
// which the e2e stack can't reach, so these CEOs' screens open on the request.

import { assert, test } from '../harness.mjs'

const LIST = '/alliance/corporations/associates/'
const BRING = `${LIST}bring/`

/** For the pull request: `E2E_SHOTS=/tmp/shots`. */
const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) {
        await page.waitForTimeout(600)
        await page.screenshot({ path: `${process.env.E2E_SHOTS}/associates-${name}.png`, animations: 'disabled' })
    }
}

const no_sideways_scroll = async (page) =>
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'the page scrolls sideways')

/** Opens the request itself: the page first asks EVE whose CEO this is, and says EVE isn't answering. */
const open_request = async (page, id) => {
    await page.locator('#associate-join[aria-busy="false"]').waitFor()
    await page.evaluate((url) => window.htmx.ajax('GET', url, { target: '#associate-join', swap: 'innerHTML' }), `/partials/associate_request_component/?request=${id}`)
}

for (const width of ['desktop', 'phone'])
    test(`Associates are filtered by name, size and age (${width})`, async ({ visit }) => {
        const { page } = await visit('anonymous', LIST, { width, expect_status: 200 })
        const shown = async () => (await page.locator('.corporation-item').filter({ visible: true }).allInnerTexts()).map((text) => text.split('\n')[0].trim())
        const expect_shown = async (names) => {
            await page.waitForFunction((count) => [...document.querySelectorAll('.corporation-item')].filter((item) => item.checkVisibility()).length === count, names.length)
            assert.deepEqual(await shown(), names)
        }
        await expect_shown(['Harbour Freight Union', 'Amber Gas Works', 'Two Rifters'])
        await no_sideways_scroll(page)
        await shot(page, `list-${width}`)

        // A menu each beside the search, or both in the phone's drawer.
        const pick = async (menu, option) => {
            await page.locator(width === 'phone' ? '.filter-line__button:visible' : '.filter-menu__button:visible', width === 'phone' ? {} : { hasText: menu }).click()
            await page.locator('.filter-option:visible').getByText(option, { exact: true }).click()
            if (width === 'phone') await page.getByRole('button', { name: 'Show the list' }).click()
        }
        await pick('Size', '10 to 49 members')
        await expect_shown(['Amber Gas Works'])
        await pick('Joined', 'New this month')
        await page.getByText('No corporations match.').waitFor()
        await page.getByRole('button', { name: 'Clear filters' }).click()
        await expect_shown(['Harbour Freight Union', 'Amber Gas Works', 'Two Rifters'])
        await page.getByRole('searchbox', { name: 'Search' }).fill('  rift ')
        await expect_shown(['Two Rifters'])
        assert.equal(await page.getByRole('link', { name: 'Bring your corporation' }).filter({ visible: true }).first().getAttribute('href'), BRING)
    })

test('a pilot with no CEO on the account is asked to sign in as one', async ({ visit }) => {
    const { page } = await visit('outsider', BRING, { width: 'phone', expect_status: 200 })
    const sign_in = page.getByRole('link', { name: 'Log in with EVE as the CEO' })
    await sign_in.waitFor()
    // Pinned to the bottom, within reach of a thumb.
    const box = await sign_in.boundingBox()
    const height = await page.evaluate(() => window.innerHeight)
    assert.ok(box.y + box.height > height - 40 && box.y + box.height <= height, `the button ends at ${box.y + box.height} of ${height}`)
    await no_sideways_scroll(page)
    await shot(page, 'sign-in-phone')
})

test('staff send a corporation back, its CEO fixes it, and staff accept it', async ({ visit }) => {
    const { page: staff } = await visit('admin', '/tasks/', { expect_status: 200 })
    const task = staff.locator('.task-row').filter({ hasText: 'Accept Boreal Foundry in EVE' })
    const dialog = staff.locator('.modal .dialog')
    await task.getByRole('button', { name: 'Accept', exact: true }).click()
    await dialog.getByText('Right-click Boreal Foundry, then View and Accept.').waitFor()
    await shot(staff, 'accept')

    await dialog.getByRole('button', { name: 'It isn’t ready' }).click()
    await dialog.getByRole('heading', { name: 'What does Arda Vell need to fix?' }).waitFor()
    // Something else needs saying what: the browser keeps an empty form.
    await dialog.getByRole('radio', { name: 'Something else' }).check()
    await dialog.getByRole('button', { name: 'Tell the CEO' }).click()
    assert.equal(await dialog.getByLabel('What to fix').evaluate((field) => field.matches(':invalid')), true)
    await dialog.getByRole('radio', { name: 'No application in EVE' }).check()
    await shot(staff, 'not-ready')
    await dialog.getByRole('button', { name: 'Tell the CEO' }).click()
    // Done tasks stay on the page, folded away.
    await task.waitFor({ state: 'hidden' })
    await staff.locator('.modal-backdrop.open').waitFor({ state: 'detached' })

    const { page: ceo } = await visit('member', BRING, { width: 'phone', expect_status: 200 })
    await open_request(ceo, 1)
    await ceo.getByText('We can’t see an application from Boreal Foundry in EVE.').waitFor()
    await ceo.getByRole('heading', { name: 'Apply to Associates' }).waitFor()
    await no_sideways_scroll(ceo)
    await shot(ceo, 'fix-phone')
    await ceo.getByRole('button', { name: 'I’ve fixed it' }).click()
    await ceo.getByText('We’ll accept Boreal Foundry in EVE and tell you there.').waitFor()

    // The link in the ticket opens the same dialog.
    const { page: again } = await visit('admin', '/tasks/?accept=1', { expect_status: 200 })
    await again.locator('.modal .dialog').getByRole('button', { name: 'Accepted in EVE' }).click()
    await again.locator('.task-row').filter({ hasText: 'Accept Boreal Foundry in EVE' }).waitFor({ state: 'hidden' })

    // A new page: the first one is still looking for its Discord thread.
    const { page: later } = await visit('member', BRING, { width: 'phone', expect_status: 200 })
    await open_request(later, 1)
    await later.getByRole('heading', { name: /^You join tomorrow at \d\d:\d\d$/ }).waitFor()
    await shot(later, 'accepted-phone')
})

test('a CEO opens the ticket, and Withdraw asks first', async ({ visit }) => {
    const { page } = await visit('coordinator', BRING, { expect_status: 200 })
    await open_request(page, 2)
    await page.getByRole('heading', { name: 'Your help ticket is open' }).waitFor()
    assert.match(await page.getByRole('link', { name: /Open the ticket/ }).getAttribute('href'), /^https:\/\/discord\.com\/channels\//)
    await page.getByRole('button', { name: 'Withdraw' }).click()
    await page.getByRole('heading', { name: 'Withdraw Quiet Harbour Holdings?' }).waitFor()
    await page.getByRole('button', { name: 'Keep it' }).click()
    await page.getByRole('heading', { name: 'Your help ticket is open' }).waitFor()
    await shot(page, 'ticket')

    // Another pilot's request is not theirs to see.
    await open_request(page, 1)
    await page.getByText('Request not found.').waitFor()
})
