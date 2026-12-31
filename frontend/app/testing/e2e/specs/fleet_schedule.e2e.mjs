// The one row of filters on the Fleet Schedule (#4075), with the fleets of
// _fleet_schedule.py and _scouting.py: one strategic fleet at Forward staging
// under the one up next, and a training and two tribe fleets at the Homebase.
// The FC is in one of the two tribe groups, the member in neither.
import { assert, test } from '../harness.mjs'

const SCHEDULE = '/fleets/upcoming/'
const row = (page) => page.getByRole('group', { name: 'Filter fleets' })
const chip = (page, name) => row(page).getByRole('button', { name })
const place = (page) => page.getByRole('combobox', { name: 'Filter fleets by form-up location' })
/** "strategic 1": a button's label and its number, whatever the case and spacing on screen. */
const labels = async (buttons) =>
    (await buttons.allInnerTexts()).map((text) => text.trim().toLowerCase().replace(/\s*(\d+)$/, ' $1'))
const picked = (page) => labels(row(page).locator('[aria-pressed="true"]'))

async function shows(page, count) {
    await page.waitForFunction((expected) =>
        [...document.querySelectorAll('.fleet-schedule-day [role="listitem"]')]
            .filter((element) => element.getClientRects().length > 0).length === expected, count)
}

for (const width of ['desktop', 'phone']) {
    test(`Fleet Schedule: kinds add up, stay in the address and survive a reload (${width})`, async ({ visit }) => {
        const { page } = await visit('fc', SCHEDULE, { width })
        await shows(page, 4)
        assert.deepEqual(await labels(row(page).getByRole('button')), ['all 4', 'strategic 1', 'training 1', 'tribe fleets 2', 'your groups 1'])
        const spotlights = await page.locator('.fleet-spotlight').count()

        await chip(page, 'Training').click()
        await shows(page, 1)
        await chip(page, 'Your groups').click()
        await shows(page, 2)
        assert.equal(new URL(page.url()).search, '?kind=training&kind=mine')
        assert.equal(await page.locator('.fleet-spotlight').filter({ visible: true }).count(), spotlights)

        await page.reload()
        await shows(page, 2)
        assert.deepEqual(await picked(page), ['training 1', 'your groups 1'])
        if (width === 'phone') {
            const box = await chip(page, 'Training').boundingBox()
            assert.ok(box.x >= 0 && box.x + box.width <= 390, 'the pick is out of sight')
            assert.equal(Math.round(box.height), 44)
        }

        await chip(page, 'All').click()
        await shows(page, 4)
        assert.equal(new URL(page.url()).search, '')
    })
}

test('Fleet Schedule: the place menu narrows the list and the numbers', async ({ visit }) => {
    const { page } = await visit('member', SCHEDULE, { width: 'desktop' })
    await shows(page, 4)
    assert.equal(await chip(page, 'Your groups').count(), 0)
    await place(page).selectOption({ label: 'Forward staging' })
    await shows(page, 1)
    assert.deepEqual(await picked(page), ['all 1'])

    await chip(page, 'Tribe fleets').click()
    await shows(page, 2)
    assert.equal(await place(page).inputValue(), '')
})

test('Fleet Schedule: an old link opens filtered, and the refresh keeps it', async ({ visit }) => {
    const { page } = await visit('member', `${SCHEDULE}?host=tribe`, { width: 'desktop' })
    await shows(page, 2)
    assert.deepEqual(await picked(page), ['tribe fleets 2'])

    const refreshed = page.waitForResponse(/upcoming_fleets_component/)
    await page.evaluate(() => window.htmx.ajax('GET', '/partials/upcoming_fleets_component/', { target: '#upcoming-fleets', swap: 'innerHTML' }))
    await refreshed
    await page.getByText('just now').first().waitFor()
    await shows(page, 2)
    assert.deepEqual(await picked(page), ['tribe fleets 2'])
})

for (const width of ['desktop', 'phone']) {
    test(`Fleet Schedule: the refresh notes its time under the list, clear of the tabs (${width})`, async ({ visit }) => {
        const { page } = await visit('member', SCHEDULE, { width })
        await shows(page, 4)
        await page.evaluate(() => window.htmx.ajax('GET', '/partials/upcoming_fleets_component/', { target: '#upcoming-fleets', swap: 'innerHTML' }))
        const note = page.getByText('Updated just now')
        await note.waitFor()
        await shows(page, 4)
        await note.scrollIntoViewIfNeeded()
        const { top, list_bottom } = await note.evaluate((element) => ({
            top: element.getBoundingClientRect().top,
            list_bottom: Math.max(...[...document.querySelectorAll('.fleet-schedule-day')].map((day) => day.getBoundingClientRect().bottom)),
        }))
        assert.ok(top >= list_bottom, `the note starts at ${top}, over the list that ends at ${list_bottom}`)
        assert.equal(await note.count(), 1)
    })
}
