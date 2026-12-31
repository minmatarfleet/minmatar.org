import assert from 'node:assert/strict'

import { test } from '../harness.mjs'

// Fleets and Campaigns on the shared layouts (#4007, docs/design/page-layouts/).

const PAGES = [
    ['fc', '/fleets/add/', 'Schedule fleet'],
    ['admin', '/fleets/upcoming/edit/123', 'Edit fleet'],
    ['member', '/fleets/start/', 'Start a fleet'],
    ['member', '/fleets/history/124', 'Fleet 124'],
    ['admin', '/fleets/history/124/aar/', 'After action report'],
    ['admin', '/campaigns/', 'Fleets'],
    ['admin', '/campaigns/new/', 'Create campaign'],
    ['admin', '/campaigns/e2e-push/', 'E2E Push'],
    ['admin', '/campaigns/e2e-push/roster/', 'E2E Push'],
    ['anonymous', '/alliance/campaigns/hek/', 'Hek Campaign Report'],
]

/** A fleet that isn't over looks its staging up in the ship data. */
const SDE = { needs_sde: true }

const shot = (name) => `${process.env.E2E_SHOTS ?? '/tmp'}/layout-fleets-${name}.png`

const bar = (page) => page.getByRole('region', { name: 'Page actions' })
const top_of_title = (page) => page.getByRole('heading', { level: 1 }).evaluate((node) => node.getBoundingClientRect().top)

for (const width of ['desktop', 'phone']) {
    test(`Fleets and Campaigns pages have the shared header @${width}`, async ({ visit }) => {
        let first
        for (const [who, path, title] of PAGES) {
            const { page } = await visit(who, path, { width, expect_status: 200 })
            await page.locator('.page-layout').getByRole('heading', { level: 1, name: title }).waitFor()
            const top = await top_of_title(page)
            first ??= top
            assert.ok(Math.abs(top - first) <= 3, `${path}: the title is at ${top}, not ${first}`)
            const [page_width, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth])
            assert.ok(page_width <= screen, `${path} is ${page_width}px wide on a ${screen}px screen`)
            await page.screenshot({ path: shot(`${path.replaceAll('/', '_')}-${width}`), fullPage: true })
        }
    })
}

test('the fleet form is sent from the bar, which names its type and time, beside a preview', async ({ visit }) => {
    const { page } = await visit('admin', '/fleets/upcoming/edit/123', { expect_status: 200 })
    const save = bar(page).getByRole('button', { name: 'Save', exact: true })
    await save.waitFor()
    await bar(page).getByText(/^Strategic, \d\d:\d\d EVE$/).waitFor()
    const [form, preview] = await Promise.all(['.fleet-form', '.fleet-form__preview'].map((part) => page.locator(part).boundingBox()))
    assert.ok(preview.x > form.x + form.width / 2, 'the preview is not beside the questions')

    await page.locator('.page-form-button').scrollIntoViewIfNeeded()
    await bar(page).waitFor({ state: 'hidden' })
})

for (const width of ['desktop', 'phone']) {
    test(`the fleet preview shows whole, with no scrollbar of its own @${width}`, async ({ visit }) => {
        const { page } = await visit('admin', '/fleets/add/', { width, expect_status: 200 })
        const preview = page.locator('.fleet-form__preview')
        await preview.locator('.discord-preview__embed').waitFor()
        await page.screenshot({ path: shot(`preview-top-${width}`) })

        const { scrolls, spilling } = await preview.evaluate((node) => ({
            scrolls: node.scrollHeight > node.clientHeight + 1 && getComputedStyle(node).overflowY !== 'visible',
            spilling: [...node.querySelectorAll('.discord-preview__message *')]
                .filter((part) => part.getBoundingClientRect().right > node.querySelector('.discord-preview__message').getBoundingClientRect().right + 1)
                .map((part) => part.className),
        }))
        assert.equal(scrolls, false, 'the preview scrolls inside the page')
        assert.deepEqual(spilling, [], 'parts of the Discord message run past its edge')

        // At the end of the form the whole message has been in view, above the bar.
        await page.locator('.page-form-button').scrollIntoViewIfNeeded()
        await page.screenshot({ path: shot(`preview-end-${width}`) })
        if (width === 'phone') return
        const [foot, screen] = await preview.evaluate((node) => [node.lastElementChild.getBoundingClientRect().bottom, window.innerHeight])
        assert.ok(foot <= screen, `the preview ends at ${foot}, below the ${screen}px screen`)
    })
}

test("a fleet's tabs sit under the title, and its button waits in the bar @phone", async ({ visit }) => {
    const { page } = await visit('member', '/fleets/upcoming/123', { width: 'phone', expect_status: 200 })
    await page.locator('.page-layout').getByRole('heading', { level: 1, name: 'Fleet 123' }).waitFor()
    const tabs = await page.getByRole('tab', { name: 'Overview' }).boundingBox()
    const form_up = await page.getByText('Form-up (EVE)').boundingBox()
    assert.ok(tabs.y < form_up.y, 'the tabs are under the form-up card')

    const button = await bar(page).getByRole('button', { name: "I'm coming" }).boundingBox()
    assert.ok(button.width > 300, `the button is ${button.width}px wide`)
    await page.getByRole('tab', { name: 'Participants' }).click()
    await page.getByText('Form-up (EVE)').waitFor({ state: 'hidden' })
    await bar(page).getByRole('button', { name: "I'm coming" }).waitFor()
}, SDE)

test('an FC with nothing to answer gets no empty bar on their own fleet @phone', async ({ visit }) => {
    const { page } = await visit('admin', '/fleets/upcoming/123#overview', { width: 'phone', expect_status: 200 })
    await page.getByText('Form-up (EVE)').waitFor()
    assert.equal(await bar(page).isVisible(), false)
}, SDE)

test('Create campaign opens the form, whose button says the same', async ({ visit }) => {
    const { page } = await visit('admin', '/campaigns/', { expect_status: 200 })
    await page.getByRole('link', { name: 'Campaigns' }).and(page.locator('[aria-current="page"]')).first().waitFor()
    await page.locator('.page-heading').getByRole('button', { name: 'Create campaign' }).click()
    await page.locator('.campaign-new').getByRole('button', { name: 'Create campaign' }).waitFor()
})

test("a campaign's tagline and dates are part of its Overview", async ({ visit }) => {
    const { page } = await visit('member', '/campaigns/e2e-push/', { expect_status: 200 })
    const tagline = page.locator('main').getByText('Hold the line', { exact: true })
    await tagline.waitFor()
    await page.getByRole('tab', { name: 'People' }).click()
    await tagline.waitFor({ state: 'hidden' })
})
