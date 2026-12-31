// Entering a time in EVE time (issue #4132): a date box and a 24-hour clock box, whatever the browser's language, and
// Universe without the empty Wormholes tab (issue #4135).

import { assert, test } from '../harness.mjs'

const day_from_now = (days) => new Date(Date.now() + days * 86_400_000).toISOString().slice(0, 10)
const start_of = (page) => page.locator('.campaign-new input[name="start_at"]')
const end_of = (page) => page.locator('.campaign-new input[name="end_at"]')

async function new_campaign(visit, width) {
    const { page } = await visit('admin', '/campaigns/new/', { width, expect_status: 200 })
    await page.locator('input[id$="-start"].flatpickr-input').waitFor()
    return page
}

for (const width of ['desktop', 'phone'])
    test(`a campaign's times are typed as a date and a 24-hour clock (${width})`, async ({ visit }) => {
        const page = await new_campaign(visit, width)
        assert.equal(await page.locator('input[type="datetime-local"], input[type="time"]').count(), 0)

        await page.locator('input[id$="-start"]').fill(day_from_now(3))
        await page.locator('input[id$="-start-clock"]').fill('18:30')
        await page.locator('input[id$="-end"]').fill(day_from_now(17))
        await page.locator('input[id$="-end-clock"]').fill('18:30')
        await page.keyboard.press('Tab')
        assert.equal(await start_of(page).inputValue(), `${day_from_now(3)}T18:30:00Z`)
        assert.equal(await end_of(page).inputValue(), `${day_from_now(17)}T18:30:00Z`)
        assert.match(await page.locator('.campaign-new__duration').innerText(), /2 weeks/)
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true)
    })

test('a day picked on the calendar keeps the clock, and the clock has no AM or PM', async ({ visit }) => {
    const page = await new_campaign(visit)
    await page.locator('input[id$="-start"]').fill(day_from_now(3))
    await page.locator('input[id$="-start-clock"]').fill('21:15')
    await page.locator('input[id$="-start"]').click()
    const calendar = page.locator('.flatpickr-calendar.open')
    await calendar.locator('.flatpickr-day:not(.flatpickr-disabled):not(.selected)').first().click()
    const picked = await page.locator('input[id$="-start"]').inputValue()
    assert.notEqual(picked, day_from_now(3))
    assert.equal(await start_of(page).inputValue(), `${picked}T21:15:00Z`)

    await page.locator('input[id$="-start-clock"]').click()
    await calendar.locator('.flatpickr-hour').waitFor()
    assert.equal(await calendar.locator('.flatpickr-am-pm').count(), 0)
})

// Issue #4132: a day without a time has the site's calendar too, on phones as well, and the day posts as before.
for (const width of ['desktop', 'phone'])
    test(`a day is typed or picked on the site's own calendar (${width})`, async ({ visit, allow }) => {
        allow(/order_line_pricing|Failed to load resource/)
        const { page } = await visit('admin', '/industry/orders/create', { width, expect_status: 200 })
        const day = page.locator('#needed_by.flatpickr-input')
        await day.waitFor()
        assert.equal(await page.locator('input[type="date"]').count(), 0)
        assert.equal(await day.inputValue(), day_from_now(14))

        await day.fill(day_from_now(3))
        await page.keyboard.press('Tab')
        assert.equal(await day.inputValue(), day_from_now(3))

        await day.click()
        const calendar = page.locator('.flatpickr-calendar.open')
        // Yesterday can't be picked: an order is for today or later.
        assert.ok(await calendar.locator('.flatpickr-day.flatpickr-disabled').count() > 0)
        await calendar.locator('.flatpickr-next-month').click()
        await calendar.locator('.flatpickr-day:not(.prevMonthDay)').nth(9).click()
        await calendar.waitFor({ state: 'hidden' })
        assert.match(await day.inputValue(), /^\d{4}-\d{2}-10$/)
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), true)
    })

test('a day picked on the calendar leaves the dialog open', async ({ visit }) => {
    const { page } = await visit('admin', '/campaigns/', { expect_status: 200 })
    await page.getByRole('button', { name: 'Create campaign' }).first().click()
    const form = page.locator('.campaign-new')
    await form.locator('input[id$="-start"]').click()
    const calendar = page.locator('.flatpickr-calendar.open')
    await calendar.locator('.flatpickr-next-month').click()
    await calendar.locator('.flatpickr-day:not(.prevMonthDay)').nth(9).click()
    await calendar.waitFor({ state: 'hidden' })
    assert.equal(await form.isVisible(), true)
    assert.match(await start_of(page).inputValue(), /-10T\d{2}:\d{2}:00Z$/)
})

test('an empty clock is asked for before the form goes', async ({ visit }) => {
    const page = await new_campaign(visit)
    await page.locator('input[id$="-start-clock"]').fill('')
    await page.keyboard.press('Tab')
    assert.equal(await start_of(page).inputValue(), '')
    assert.equal(await page.locator('input[id$="-start-clock"]').evaluate((input) => input.checkValidity()), false)
})

test('an optional time asks for its other half only once one is filled', async ({ visit }) => {
    const { page } = await visit('admin', '/brs/new/', { expect_status: 200 })
    const clock = page.locator('#brs-fight-0-start-clock')
    await page.locator('#brs-fight-0-start.flatpickr-input').waitFor()
    assert.equal(await clock.evaluate((input) => input.checkValidity()), true)
    await page.locator('#brs-fight-0-start').fill(day_from_now(-1))
    await page.keyboard.press('Tab')
    assert.equal(await clock.evaluate((input) => input.checkValidity()), false)
    await clock.fill('19:00')
    await page.keyboard.press('Tab')
    assert.equal(await page.locator('input[name="fight_0_start"]').inputValue(), `${day_from_now(-1)}T19:00:00Z`)
})

for (const persona of ['anonymous', 'admin'])
    test(`Universe has no Wormholes tab (${persona})`, async ({ visit }) => {
        const { page } = await visit(persona, '/universe/', { expect_status: 200 })
        await page.getByRole('tab', { name: 'Locations' }).waitFor()
        assert.equal(await page.getByRole('tab', { name: /Wormholes/ }).count(), 0)
        // An old link to it opens Locations.
        await page.goto(new URL('/universe/#wormholes', page.url()).href)
        await page.reload()
        await page.getByRole('tab', { name: 'Locations', selected: true }).waitFor()
    })

test('copying a fleet asks for its new start on a 24-hour clock, inside the dialog', async ({ visit }) => {
    const { page } = await visit('admin', '/fleets/upcoming/123#settings', { expect_status: 200 })
    await page.locator('#fleet-settings-content').getByRole('button', { name: 'Copy this fleet' }).first().click()
    const form = page.locator('form.fleet-copy:visible')
    const clock = form.locator('input[name="eve_time"]')
    await form.locator('input[name="eve_date"]').click()
    const calendar = page.locator('.flatpickr-calendar.open')
    await calendar.locator('.flatpickr-next-month').click()
    await calendar.locator('.flatpickr-day:not(.prevMonthDay)').nth(9).click()
    assert.match(await form.locator('input[name="eve_date"]').inputValue(), /-10$/)
    await clock.fill('02:30')
    await page.keyboard.press('Tab')
    assert.equal(await clock.inputValue(), '02:30')
    // The browser runs in UTC, so the pilot's time is the EVE time, in the one colour of a local time (#f1d9a0).
    const local = form.locator('.fleet-copy__local b')
    assert.match(await local.innerText(), /02:30 your time$/)
    assert.equal(await local.evaluate((text) => getComputedStyle(text).color), 'rgb(241, 217, 160)')
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/fleet_copy.png` })
}, { needs_sde: true })

test('the dates under the home page pictures are not dimmed with them', async ({ visit }) => {
    const { page } = await visit('anonymous', '/', { expect_status: 200 })
    const thumbs = page.locator('.landing-reel__thumb')
    await thumbs.nth(1).waitFor()
    assert.deepEqual([...new Set(await thumbs.evaluateAll((all) => all.map((thumb) => getComputedStyle(thumb).opacity)))], ['1'])
})

test('campaign cards write ISK short on a phone', async ({ visit }) => {
    const { page } = await visit('admin', '/campaigns/', { width: 'phone', expect_status: 200 })
    await page.locator('.isk-stat').first().waitFor()
    for (const isk of await page.locator('.isk-stat').allInnerTexts()) assert.match(isk, /^\d+(\.\d+)?[TBMK]\sISK$/)
})
