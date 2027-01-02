// One opened fit (#3802, #4062), in the viewer and on its own page: its ring,
// what it is over by, what it costs, the skill plan and who flies it. "Fitter Main" is short of CPU, "Fitter Alt" isn't.

import { assert, test } from '../harness.mjs'

const NAME = 'Rail Links Brutix'
const SDE = { needs_sde: true }

async function fit_path(page) {
    const link = page.locator('a[href*="/ships/fittings/normal/"]').getByText(NAME).locator('xpath=ancestor-or-self::a')
    return new URL(await link.first().getAttribute('href'), page.url()).pathname
}

async function open_page(visit, who, options = {}) {
    const list = await visit(who, '/ships/fittings/', { expect_status: 200 })
    return visit(who, await fit_path(list.page), { expect_status: 200, ...options })
}

const no_overflow = async (page) => {
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
    assert.ok(overflow <= 0, `the page is ${overflow}px too wide`)
}

const pick = async (page, from, to) => {
    await page.getByRole('button', { name: `${from}, pick another character` }).click()
    await page.getByRole('button', { name: to, exact: true }).click()
    await page.getByRole('button', { name: `${to}, pick another character` }).waitFor({ state: 'attached' })
}

for (const width of ['desktop', 'phone']) {
    test(`the ring says what it is over by, and leads to the swaps @${width}`, async ({ visit }) => {
        const { page } = await open_page(visit, 'fitter', { width })
        await page.getByRole('heading', { name: NAME, level: 1 }).waitFor()
        const over = page.locator('#fitting-over')
        assert.match(await over.innerText(), /^[\d.]+ CPU( and [\d,.]+ PG)? over for Fitter Main/)
        assert.equal(await page.locator('.fitting-ring__number--cpu.is-over').count(), 1)
        await over.getByRole('button', { name: 'See swaps' }).click()
        assert.equal(await page.getByRole('tab', { name: 'Skill plan' }).getAttribute('aria-selected'), 'true')
        const swaps = page.locator('#fitting-swaps')
        await swaps.getByRole('heading', { name: /^Swap \d+ modules? to fit$/ }).waitFor()
        await page.waitForFunction(() => {
            const { top, bottom } = document.getElementById('fitting-swaps').getBoundingClientRect()
            return top < window.innerHeight && bottom > 0
        })
        await no_overflow(page)
    }, SDE)

    test(`every module on the ring is in reach, and none leave it @${width}`, async ({ visit }) => {
        const { page } = await open_page(visit, 'anonymous', { width })
        const slots = await page.evaluate(() => {
            document.querySelector('.fitting-ring__stage').scrollIntoView({ block: 'center' })
            const stage = document.querySelector('.fitting-ring__stage').getBoundingClientRect()
            return [...document.querySelectorAll('.fitting-ring__slot')].map((slot) => {
                const { left, top, right, bottom } = slot.getBoundingClientRect()
                return {
                    inside: left >= stage.left - 1 && right <= stage.right + 1 && top >= stage.top - 1 && bottom <= stage.bottom + 1,
                    // Nothing covers its middle, such as the module beside it.
                    on_top: slot.contains(document.elementFromPoint((left + right) / 2, (top + bottom) / 2)),
                }
            })
        })
        assert.ok(slots.length > 10, `${slots.length} slots`)
        assert.ok(slots.every(({ inside }) => inside), 'a slot leaves the ring')
        assert.ok(slots.every(({ on_top }) => on_top), 'a slot is covered')
    }, SDE)

    test(`Copy is in reach, and EFT opens under the ring @${width}`, async ({ visit }) => {
        const { page } = await open_page(visit, 'fitter', { width })
        const eft = page.locator('.fitting-extras__eft')
        await eft.waitFor({ state: 'hidden' })
        await page.getByText('EFT', { exact: true }).click()
        await eft.waitFor()
        assert.match(await eft.innerText(), /^\[Brutix Navy Issue, /)
        await page.locator('.fitting-ring__stage').waitFor()
        await page.getByText('EFT', { exact: true }).click()
        await eft.waitFor({ state: 'hidden' })
        const copy = page.getByRole('button', { name: 'Copy fit', exact: true }).locator('visible=true').first()
        const box = await copy.boundingBox()
        assert.ok(box.y >= 0 && box.y + box.height <= page.viewportSize().height, 'Copy is off the screen')
    }, SDE)
}

test('pointing at a module names it', async ({ visit }) => {
    const { page } = await open_page(visit, 'fitter')
    const module = page.locator('.fitting-ring__slot[data-module]').first()
    const name = (await module.getAttribute('aria-label')).split(',')[0]
    await module.hover()
    assert.equal(await page.locator('.fitting-ring__name').innerText(), name)
}, SDE)

test('on a phone a tap opens the module in a drawer, with the ones beside it', async ({ visit }) => {
    const { page } = await open_page(visit, 'fitter', { width: 'phone' })
    const modules = page.locator('.fitting-ring__slot[data-module]')
    const name = async (index) => (await modules.nth(index).getAttribute('aria-label')).split(',')[0]
    await modules.first().click()
    const drawer = page.locator('.fitting-ring__drawer')
    await drawer.waitFor()
    assert.equal(await drawer.locator('b').innerText(), await name(0))
    // CPU and power grid with this pilot's skills.
    assert.match(await drawer.locator('small').innerText(), /slot, [\d,.]+ CPU/)
    await drawer.getByRole('button', { name: 'Next module' }).click()
    assert.equal(await drawer.locator('b').innerText(), await name(1))
    await page.keyboard.press('Escape')
    await drawer.waitFor({ state: 'hidden' })
}, SDE)

test('another character is checked in place, and Copy turns red', async ({ visit }) => {
    const { page } = await open_page(visit, 'fitter')
    const variant = () => page.locator('#fitting-copy-header button', { hasText: 'Copy fit' }).evaluate((el) => el.dataset.variant)
    assert.equal(await variant(), 'secondary')
    await page.locator('#fitting-copy-header').getByRole('button', { name: 'Copy with swaps' }).waitFor()
    await page.getByRole('tab', { name: 'Skill plan' }).click()
    await pick(page, 'Fitter Main', 'Fitter Alt')
    await page.locator('.fitting-over').waitFor({ state: 'detached' })
    assert.equal(await page.locator('.fitting-ring__number.is-over').count(), 0)
    assert.equal(await page.locator('#fitting-copy-header').getByRole('button', { name: 'Copy with swaps' }).count(), 0)
    assert.equal(await variant(), 'primary')
    assert.equal(await page.getByRole('tab', { name: 'Skill plan' }).getAttribute('aria-selected'), 'true')
}, SDE)

test('the skill plan is what the pilot has left, for either goal', async ({ visit }) => {
    const { page } = await open_page(visit, 'fitter')
    await page.getByRole('tab', { name: 'Skill plan' }).click()
    const plan = page.locator('#fitting-skill-plan')
    const goal = plan.getByRole('combobox', { name: 'Train until' })
    assert.equal(await goal.evaluate((el) => el.selectedOptions[0].text), 'Ready to fly')
    const rows = () => plan.locator('[data-goal] li:visible').count()
    const ready = await rows()
    assert.ok(ready > 0)
    assert.doesNotMatch(await plan.innerText(), / SP$/m)
    await goal.selectOption('Fully trained')
    await plan.locator('[data-goal="trained"]').waitFor()
    await plan.locator('[data-goal="ready"]').waitFor({ state: 'hidden' })
    assert.ok(await rows() >= ready)
    await pick(page, 'Fitter Main', 'Fitter Alt')
    await plan.getByText('Nothing left to train').locator('visible=true').waitFor()
}, SDE)

async function open_viewer(visit, who, width) {
    const list = await visit(who, '/ships/doctrines/?tab=home', { expect_status: 200 })
    const href = await list.page.getByRole('link', { name: 'Rail Links' }).first().getAttribute('href')
    const { page } = await visit(who, href, { width, expect_status: 200 })
    await page.locator('.doctrine-ship').first().getByRole('heading').click()
    const dialog = page.locator('dialog.fitting-view')
    await dialog.locator('.fitting-ring__stage').waitFor()
    return { page, dialog }
}

test('the viewer shows the same, with Copy and Share in its header', async ({ visit }) => {
    const { dialog } = await open_viewer(visit, 'fitter', 'desktop')
    await dialog.locator('header').getByRole('button', { name: 'Copy fit' }).waitFor()
    await dialog.locator('header').getByRole('button', { name: 'Copy a link to this fit' }).waitFor()
    await dialog.getByRole('heading', { name: 'Who flies it' }).waitFor()
    assert.deepEqual((await dialog.getByRole('tab').allInnerTexts()).map((name) => name.trim().toLowerCase()), ['overview', 'skill plan', 'history'])
}, SDE)

test('the viewer on a phone keeps Copy in reach and closes', async ({ visit }) => {
    const { page, dialog } = await open_viewer(visit, 'fitter', 'phone')
    const bar = dialog.locator('#fitting-copy-bar')
    await bar.getByRole('button', { name: 'Copy with swaps' }).waitFor()
    const box = await bar.boundingBox()
    assert.ok(box.y + box.height <= page.viewportSize().height, 'the bar is below the screen')
    await dialog.getByRole('tab', { name: 'History' }).click()
    await dialog.locator('.fitting-history__change').first().waitFor()
    assert.equal(await dialog.getByRole('heading', { name: 'Who flies it' }).isVisible(), false)
    await dialog.getByRole('button', { name: 'Close' }).click()
    await dialog.waitFor({ state: 'hidden' })
}, SDE)

test('signed out it is every skill at V in skill points, with no pilots', async ({ visit }) => {
    const { page } = await open_page(visit, 'anonymous', { width: 'phone' })
    assert.equal(await page.getByText('Who flies it').count(), 0)
    await page.getByRole('tab', { name: 'Skill plan' }).click()
    const plan = page.locator('#fitting-skill-plan')
    await plan.getByText('With every skill at V').waitFor()
    await plan.getByRole('link', { name: 'Sign in to use yours' }).waitFor()
    await plan.getByText(/^[\d,]+ SP$/).locator('visible=true').waitFor()
    await plan.getByRole('button', { name: 'Copy skill plan' }).locator('visible=true').waitFor()
    assert.doesNotMatch(await plan.innerText(), /\d days/)
}, SDE)

for (const width of ['desktop', 'phone']) {
    test(`signed out the history says what changed and who changed it @${width}`, async ({ visit }) => {
        const { page } = await open_page(visit, 'anonymous', { width })
        await page.getByRole('tab', { name: 'History' }).click()
        const rows = page.locator('.fitting-history__change')
        await rows.first().waitFor()
        assert.equal(await rows.count(), 2)
        const [newest, oldest] = [rows.nth(0), rows.nth(1)]
        assert.match(await newest.innerText(), /Warp Scrambler[\s\S]*Fitter Main/)
        assert.match(await oldest.innerText(), /Cargo/)
        assert.doesNotMatch(await oldest.innerText(), /Fitter/)
        await page.getByText(/^Changes before (Sun 5 Apr|5 Apr 2026) weren’t kept\.$/).waitFor()
        await newest.locator('summary').click()
        await newest.getByText('Long point for the links.').waitFor()
        await newest.getByText(width === 'phone' ? 'was Stasis Webifier II' : 'Stasis Webifier II', { exact: true }).waitFor()
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
        assert.ok(overflow <= 0, `the page is ${overflow}px too wide`)
    }, SDE)
}

test('the old address of the 3D page opens the fit', async ({ visit }) => {
    const list = await visit('anonymous', '/ships/fittings/', { expect_status: 200 })
    const path = await fit_path(list.page)
    const { page } = await visit('anonymous', path.replace('/normal/', '/render/'), { expect_status: 200 })
    assert.equal(new URL(page.url()).pathname, path)
    await page.locator('.fitting-ring__stage').waitFor()
}, SDE)

// The 3D ship comes from other sites, so these answer for them.
async function open_with_model(visit, { width, event }) {
    const { page } = await visit('member', '/ships/fittings/', { width, expect_status: 200 })
    const asked = []
    await page.context().route(/EVE_Model_Gallery|model-viewer/, async (route) => {
        asked.push(route.request().url())
        // A viewer that answers at once.
        await route.fulfill({
            contentType: 'text/javascript',
            headers: { 'access-control-allow-origin': '*' },
            body: `customElements.define('model-viewer', class extends HTMLElement { set src(url) { setTimeout(() => this.dispatchEvent(new Event('${event}'))) } })`,
        })
    })
    await page.goto(new URL(await fit_path(page), page.url()).href, { waitUntil: 'networkidle' })
    return { page, asked }
}

test('the ship is in 3D on a large screen, in the place of its picture', async ({ visit }) => {
    const { page, asked } = await open_with_model(visit, { width: 'desktop', event: 'load' })
    await page.locator('.fitting-ship.is-3d model-viewer').waitFor()
    assert.equal(asked.length, 1)
    assert.equal(await page.locator('.fitting-ship__picture').isVisible(), false)
}, SDE)

test('a 3D ship that does not load leaves the picture', async ({ visit }) => {
    const { page, asked } = await open_with_model(visit, { width: 'desktop', event: 'error' })
    assert.equal(asked.length, 1)
    await page.locator('model-viewer').waitFor({ state: 'detached' })
    assert.equal(await page.locator('.fitting-ship__picture').isVisible(), true)
}, SDE)

test('a phone never asks for the 3D ship', async ({ visit }) => {
    const { page, asked } = await open_with_model(visit, { width: 'phone', event: 'load' })
    assert.deepEqual(asked, [])
    assert.equal(await page.locator('.fitting-ship__picture').isVisible(), true)
}, SDE)

test('the pop-up has the nebula behind the fit, on a guide too', async ({ visit }) => {
    // A guide needs no ship data for its pop-up, so this also runs where that is missing.
    const { page } = await visit('member', '/learning/guides/faction-warfare-isk-guide/', { width: 'desktop', expect_status: 200 })
    const background = await page.locator('.fitting-view__panel').first().evaluate((panel) => getComputedStyle(panel).backgroundImage)
    assert.match(background, /linear-gradient.*fitting-cover\.jpg/)
})
