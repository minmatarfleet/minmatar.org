// Forms and lists drawn wrong (#4119, #4120, #4121, #4123): what is measured here only shows in a browser.

import { assert, test } from '../harness.mjs'

const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) await page.screenshot({ path: `${process.env.E2E_SHOTS}/forms-${name}.png` })
}

test('a list to pick several fittings from stays clear of the label under it', async ({ visit }) => {
    for (const width of ['desktop', 'phone']) {
        const { page } = await visit('admin', '/ships/doctrines/propose/', { width })
        await page.locator('select[multiple]').first().scrollIntoViewIfNeeded()
        await shot(page, `propose-${width}`)
        const overlaps = await page.evaluate(() => [...document.querySelectorAll('select[multiple]')].flatMap((select) => {
            const next = [...document.querySelectorAll('main label')].find((label) =>
                select.compareDocumentPosition(label) & Node.DOCUMENT_POSITION_FOLLOWING)
            return next && next.getBoundingClientRect().top < select.getBoundingClientRect().bottom ? [select.name] : []
        }))
        assert.ok(await page.locator('select[multiple]').count() > 1, 'the form has no lists to pick from')
        assert.deepEqual(overlaps, [], `lists over the next label (${width})`)
    }
})

test('the new event form has the main column and its preview the side one', async ({ visit }) => {
    const { page } = await visit('admin', '/alliance/tribes/901/902/events/new/')
    await shot(page, 'event-desktop')
    const form = await page.locator('#tribe-event-form').boundingBox()
    const preview = await page.locator('.tribe-event-aside').boundingBox()
    assert.ok(form.width > 600, `the form is ${Math.round(form.width)}px wide`)
    assert.ok(preview.x >= form.x + form.width, 'the preview is not beside the form')
    assert.ok(preview.width < form.width / 2, `the preview is ${Math.round(preview.width)}px wide`)

    // The preview is outside the form now: it still follows what is typed.
    await page.locator('#tribe-event-form input[name="title"]').fill('Dread practice')
    await page.locator('#tribe-event-form').getByRole('radio', { name: /A location/ }).check({ force: true })
    // A location needs an end time; its picker is a flatpickr.
    await page.locator('#tribe-event-form input[name="end_time"]').evaluate((input) => {
        input.value = '23:30'
        input.dispatchEvent(new Event('change', { bubbles: true }))
    })
    await page.locator('#tribe-event-form input[name="location"]').fill('Amamake')
    await page.locator('.tribe-event-aside').getByText('Dread practice').waitFor()
    await shot(page, 'event-preview')
})

test('on a phone the event preview goes under the form @phone', async ({ visit }) => {
    const { page } = await visit('admin', '/alliance/tribes/901/902/events/new/', { width: 'phone' })
    await shot(page, 'event-phone')
    const form = await page.locator('#tribe-event-form').boundingBox()
    const preview = await page.locator('.tribe-event-aside').boundingBox()
    assert.ok(preview.y >= form.y + form.height, 'the preview is not under the form')
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), 'the page scrolls sideways')
})

for (const [persona, path] of [
    ['leader', '/alliance/corporations/applications/'],
    ['leader', '/alliance/corporations/applications/records/'],
    ['admin', '/alliance/corporations/members/'],
    ['admin', '/alliance/corporations/members/unregistered/'],
    ['admin', '/character/assets/user/'],
])
    test(`${path} keeps the arrow inside its filter on a phone @phone`, async ({ visit }) => {
        const { page } = await visit(persona, path, { width: 'phone' })
        await shot(page, `filter-${path.replaceAll('/', '-')}`)
        const box = page.locator('.page-heading__toolbar :is(select:visible, .select-finder > button)').first()
        const field = await box.boundingBox()
        const arrow = await box.locator('xpath=following-sibling::*[local-name()="svg"]').boundingBox()
        assert.ok(arrow.x + arrow.width <= field.x + field.width, `the arrow ends at ${arrow.x + arrow.width}, the box at ${field.x + field.width}`)
    })

/** The names in an admin list that are cut off, or squeezed under 110px. */
const squeezed = (page, names) => page.locator(names).evaluateAll((all) => all
    .filter((name) => name.offsetParent)
    .filter((name) => name.scrollWidth > name.clientWidth || name.closest('td').clientWidth < 140)
    .map((name) => `${name.textContent.trim()} (${name.clientWidth}px)`))

for (const [name, path, names] of [
    ['ESI health, corporations', '/manage/esi-health/', '#esi-corp-list .manage-who__name'],
    ['ESI health, pilots', '/manage/esi-health/#pilots', '#esi-pilot-list .manage-who__name'],
    ['ESI health, scope changes', '/manage/esi-health/#scopes', '#esi-health-scopes .manage-who__name'],
    ['Automatic tasks', '/tasks/settings/rules/', '.manage-who__name'],
])
    test(`${name}: names can be read on a phone @phone`, async ({ visit }) => {
        const { page } = await visit('admin', path, { width: 'phone' })
        await page.locator(names).first().waitFor()
        await shot(page, `list-${name.replaceAll(/\W+/g, '-')}`)
        assert.deepEqual(await squeezed(page, names), [])
    })

test('Orders and prices: the strategy can be read on a phone @phone', async ({ visit }) => {
    const { page } = await visit('admin', '/industry/orders/manage/', { width: 'phone' })
    const strategy = page.locator('#industry-manage-pricing select').first()
    await strategy.waitFor()
    await strategy.scrollIntoViewIfNeeded()
    await shot(page, 'pricing')
    const { width } = await strategy.boundingBox()
    const location = await page.locator('#industry-manage-locations input[name="short_name"]').first().boundingBox()
    assert.ok(location.width >= 100, `the location's name box is ${Math.round(location.width)}px wide`)
    assert.ok(width >= 140, `the strategy box is ${Math.round(width)}px wide`)
})
