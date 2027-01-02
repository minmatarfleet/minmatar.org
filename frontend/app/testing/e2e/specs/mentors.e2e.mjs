// Mentors on one page (#4002): Your classes above the mentors, the gear at the end of the tabs, the program in Admin.
// The fleet commander mentors (_mentors.py). Desktop answers one request and phone the other, so each finds its own.

import { assert, test } from '../harness.mjs'

const tabs = (page) => page.getByRole('navigation', { name: 'Learning Center sections' }).filter({ visible: true })
const rows = (page) => page.locator('#mentors-home .mentor-row[name="your-classes"]')
const row = (page, text) => rows(page).filter({ hasText: text })
const open_rows = (page) => page.locator('#mentors-home .mentor-row[name="your-classes"][open]')
const states = async (page) => (await rows(page).locator('.mentor-row__state').allInnerTexts()).map((text) => text.replace(/\s+/g, ' '))
const settled = (page) => page.waitForTimeout(400)

async function no_sideways_scroll(page) {
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
    assert.ok(overflow <= 0, `the page scrolls sideways by ${overflow}px`)
}

async function shoot(page, name) {
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/mentors-${name}.png`, fullPage: true })
}

// Runs first: the count and the order before anything is answered.
test('a mentor sees requests, then classes to close, then booked ones, one open at a time', async ({ visit }) => {
    const { page } = await visit('fc', '/learning/mentors/', { expect_status: 200 })
    await page.getByRole('heading', { name: 'Your classes' }).waitFor()
    const shown = await states(page)
    assert.deepEqual(shown.slice(0, 3), ['Asking you', 'Asking you', 'How did it go?'])
    assert.equal(shown.length, 6)
    assert.ok(shown.slice(3).every((state) => /EVE$/.test(state)), shown.join(' | '))
    assert.match(await tabs(page).getByRole('link', { name: /^Mentors/ }).innerText(), /2$/)
    assert.equal(await page.getByRole('link', { name: 'Class requests' }).count(), 0)

    assert.equal(await open_rows(page).count(), 1)
    await open_rows(page).getByRole('button', { name: 'Accept' }).waitFor()
    await shoot(page, 'mentor-desktop')
    const booked = row(page, 'Member Pilot')
    await booked.locator('summary').click()
    assert.equal(await open_rows(page).count(), 1)
    for (const name of ['Add Leading a fleet, Member Pilot to calendar', 'Change time', 'Cancel'])
        await booked.getByRole('button', { name }).waitFor()
    await booked.getByRole('link', { name: 'Message on Discord' }).waitFor()
    await shoot(page, 'booked-desktop')
})

for (const width of ['desktop', 'phone']) {
    test(`passing a request takes it off the list and off the tab's count @${width}`, async ({ visit }) => {
        const { page } = await visit('fc', '/learning/mentors/', { width })
        await rows(page).first().waitFor()
        await no_sideways_scroll(page)
        const waiting = (await states(page)).filter((state) => state === 'Asking you').length
        await shoot(page, `mentor-${width}`)
        await open_rows(page).getByRole('button', { name: 'Pass' }).click()
        await page.waitForFunction((count) => document.querySelectorAll('#mentors-home .mentor-row__state.is-waiting').length === count, waiting)
        const label = (await tabs(page).getByRole('link', { name: /^Mentors/ }).innerText()).replace(/\s+/g, ' ')
        assert.match(label, waiting > 1 ? new RegExp(`${waiting - 1}$`) : /mentors$/i)
        await no_sideways_scroll(page)
    })

    test(`the gear is on every Learning Center tab and opens Mentor settings @${width}`, async ({ visit }) => {
        const { page } = await visit('fc', '/learning/', { width })
        for (const path of ['/learning/fleet-roles/', '/learning/skillplans/', '/learning/mentors/']) {
            await page.goto(new URL(path, page.url()).href)
            await settled(page)
            await tabs(page).getByRole('link', { name: 'Mentor settings' }).waitFor()
            // On a phone the tabs that don't fit are in the More menu; the gear and Mentors never are.
            if (width === 'desktop')
                assert.equal(await tabs(page).locator('.section-tab').filter({ visible: true }).count(), 5, path)
        }
        await tabs(page).getByRole('link', { name: 'Mentor settings' }).click()
        await page.waitForURL(/\/learning\/mentors\/settings\/$/)
        await page.getByText('Taking requests').waitFor()
        assert.equal(await tabs(page).getByRole('link', { name: 'Mentor settings' }).getAttribute('aria-current'), 'page')
        await no_sideways_scroll(page)
        await shoot(page, `settings-${width}`)
    })

    test(`a pilot sees the class they booked, closed, with every action inside @${width}`, async ({ visit }) => {
        const { page } = await visit('member', '/learning/mentors/', { width })
        await rows(page).first().waitFor()
        assert.equal(await open_rows(page).count(), 0)
        assert.equal(await tabs(page).getByRole('link', { name: 'Mentor settings' }).count(), 0)
        await shoot(page, `pilot-${width}`)
        const booked = row(page, 'with Fleet Commander')
        await booked.locator('summary').click()
        await booked.getByText('Bring a cheap frigate.').waitFor()
        await booked.getByRole('button', { name: 'Cancel' }).waitFor()
        assert.equal(await booked.getByRole('button', { name: 'Change time' }).count(), 0)
        await no_sideways_scroll(page)
        await shoot(page, `pilot-open-${width}`)
    })

    test(`the program is in Admin, with every tab @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/learning/manage/?screen=mentors', { width, expect_status: 200 })
        const program = page.getByRole('navigation', { name: 'Mentors' })
        await page.getByText('Mentoring now').waitFor()
        assert.equal(await page.getByRole('link', { name: 'Create a class' }).count(), 0)
        await no_sideways_scroll(page)
        await shoot(page, `admin-people-${width}`)
        for (const [name, text] of [['Classes', 'Scanning'], ['Reports', 'The overview finally makes sense.'], ['Metrics', 'Waiting by timezone']]) {
            await program.getByRole('link', { name }).click()
            await page.waitForURL(new RegExp(`section=${name.toLowerCase()}`))
            await page.getByText(text).first().waitFor()
            await no_sideways_scroll(page)
            await shoot(page, `admin-${name.toLowerCase()}-${width}`)
        }
    })
}

test('a mentor accepts from the open row and closes a class that happened', async ({ visit }) => {
    const { page } = await visit('fc', '/learning/mentors/')
    const closing = rows(page).filter({ has: page.locator('.is-waiting', { hasText: 'How did it go?' }) }).first()
    if (!await closing.evaluate((element) => element.open)) await closing.locator('summary').click()
    await closing.getByRole('button', { name: 'Answer' }).click()
    await page.getByRole('radio', { name: 'Yes, done' }).check()
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    await page.waitForFunction(() => ![...document.querySelectorAll('#mentors-home .mentor-row__state')].some((element) => element.textContent.includes('How did it go?')))
    await rows(page).first().waitFor()

    await row(page, 'Member Pilot').locator('summary').click()
    await row(page, 'Member Pilot').getByRole('button', { name: 'Change time' }).click()
    await page.getByRole('button', { name: 'Save the new time' }).click()
    await page.getByRole('status').getByText(/^Saved\. You each have a DM|^That's already the time/).waitFor()
})

test('approving someone who asked to mentor takes the count off People', async ({ visit }) => {
    const { page } = await visit('admin', '/learning/manage/?screen=mentors')
    const program = page.getByRole('navigation', { name: 'Mentors' })
    assert.match(await program.getByRole('link', { name: /^People/ }).innerText(), /1$/)
    await page.getByRole('button', { name: 'Approve' }).click()
    await page.waitForFunction(() => /^people$/i.test(document.querySelector('#admin-tabs [data-tab="people"]').innerText.trim()))
    assert.equal(await page.getByRole('button', { name: 'Approve' }).count(), 0)
})

test('old addresses lead to the new places', async ({ visit }) => {
    const { page } = await visit('admin', '/learning/mentors/mentees/')
    assert.equal(new URL(page.url()).pathname, '/learning/mentors/')
    await page.goto(new URL('/learning/mentors/metrics/?period=365', page.url()).href)
    assert.match(page.url(), /\/learning\/manage\/\?screen=mentors&section=metrics&period=365$/)
    await page.goto(new URL('/learning/mentors/admin/?section=reports', page.url()).href)
    assert.match(page.url(), /\/learning\/manage\/\?screen=mentors&section=reports$/)
})

test('a signed-out visitor sees the mentors, and signs in from a Discord link', async ({ visit }) => {
    const { page } = await visit('anonymous', '/learning/mentors/', { expect_status: 200 })
    await page.getByRole('heading', { name: 'Fleet Commander' }).waitFor()
    assert.equal(await page.getByRole('heading', { name: 'Your classes' }).count(), 0)
    // The sign-in page keeps where they were going.
    const response = await page.request.get(new URL('/learning/mentors/mentees/', page.url()).href)
    assert.match(response.headers()['set-cookie'] ?? '', /redirect_after_auth=\/learning\/mentors\/mentees\//)
})

test('asking a mentor closes the pop-up and says so in a toast; asking twice says why in the pop-up', async ({ visit }) => {
    const ask = async (width) => {
        const { page } = await visit('member', '/learning/mentors/', { width })
        await page.getByRole('button', { name: 'Request', exact: true }).last().click()
        const dialog = page.getByRole('dialog').filter({ has: page.locator('#mentor-request-form'), visible: true })
        await dialog.locator('label:has(input[name="weekday_brackets"]:not(:checked))').first().click()
        await dialog.getByRole('button', { name: 'Send request' }).click()
        return { page, dialog }
    }
    const first = await ask('desktop')
    await first.page.getByRole('status').getByText(/has your request$/).waitFor()
    await first.dialog.waitFor({ state: 'hidden' })
    await shoot(first.page, 'asked-desktop')

    const again = await ask('phone')
    await again.dialog.getByText('You already have this class asked or booked.').waitFor()
    assert.equal(await again.page.getByText(/has your request$/).count(), 0)
    await shoot(again.page, 'asked-again-phone')
})
