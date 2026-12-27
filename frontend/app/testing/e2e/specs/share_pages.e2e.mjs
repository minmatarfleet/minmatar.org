import { assert, test } from '../harness.mjs'

// Sharing a page from its title, and what its views become (#3979, docs/design/share-and-headers/).

const share = (page) => page.getByRole('button', { name: 'Share this page' })
const pilot_id = (token) => JSON.parse(Buffer.from(token.split('.')[1], 'base64url')).user_id
const copies = (page) => page.context().grantPermissions(['clipboard-read', 'clipboard-write'])
const copied = (page) => page.evaluate(() => navigator.clipboard.readText())
const rows = (page) => page.locator('.account-referrals__row[role=listitem]')

for (const width of ['desktop', 'phone']) {
    test(`the icon at the end of a title copies the page's link with the pilot's code @${width}`, async ({ visit, stack }) => {
        const { page } = await visit('member', '/universe/?view=staging', { width, expect_status: 200 })
        await copies(page)
        // Playwright's Chromium has no share sheet, so phones copy too.
        await page.evaluate(() => { navigator.share = undefined })
        assert.equal(await share(page).count(), 1)

        await share(page).click()
        await page.getByText('Link copied').waitFor()
        const link = new URL(await copied(page))
        assert.equal(link.pathname, '/universe/')
        assert.equal(link.searchParams.get('view'), 'staging')
        assert.equal(link.searchParams.get('ref'), String(pilot_id(stack.personas.member.token)))
        await page.getByText('Link copied').waitFor({ state: 'hidden' })
    })
}

test('on a phone the icon opens the share sheet @phone', async ({ visit }) => {
    const { page } = await visit('member', '/brs/', { width: 'phone', expect_status: 200 })
    await page.evaluate(() => { navigator.share = async (data) => { window.shared = data } })
    await share(page).click()
    await page.waitForFunction(() => window.shared)
    assert.match((await page.evaluate(() => window.shared)).url, /\/brs\/\?ref=\d+$/)
    assert.equal(await page.getByText('Link copied').isVisible(), false)
})

test('a title that ends at the edge of a phone never makes the page scroll sideways @phone', async ({ visit }) => {
    // One page in the old layout and one in PageLayout: their edges differ.
    for (const path of ['/alliance/corporations/cinder-vanguard/', '/universe/']) {
        const { page } = await visit('member', path, { width: 'phone', expect_status: 200 })
        await share(page).waitFor()
        // Longer a hair at a time, so the icon passes every place on the line.
        const widest = await page.evaluate(() => {
            const title = document.querySelector('.page-title h1')
            let widest = 0
            title.textContent = ''
            for (let length = 0; length < 200; length++) {
                title.textContent += '\u200Ai'
                widest = Math.max(widest, document.documentElement.scrollWidth - window.innerWidth)
            }
            return widest
        })
        assert.ok(widest <= 0, `${path} scrolls sideways by ${widest}px`)
    }
})

test('signed out, the copied link has no code', async ({ visit }) => {
    const { page } = await visit('anonymous', '/brs/?ref=1', { expect_status: 200 })
    await copies(page)
    await share(page).click()
    await page.getByText('Link copied').waitFor()
    assert.match(await copied(page), /\/brs\/$/)
})

test('pages only you can use have no share icon', async ({ visit }) => {
    for (const path of ['/account/', '/brs/new/']) {
        const { page } = await visit('admin', path, { expect_status: 200 })
        await page.getByRole('heading', { level: 1 }).first().waitFor()
        assert.equal(await share(page).count(), 0, path)
    }
})

test('each page opened from a link counts under its own name in Referrals', async ({ visit, stack }) => {
    const ref = pilot_id(stack.personas.leader.token)
    const { page: visitor } = await visit('anonymous', '/market/', { expect_status: 200 })
    await visitor.context().setExtraHTTPHeaders({ 'x-forwarded-for': '203.0.113.79' })
    // The second visit to a page doesn't count again.
    for (const path of ['/universe/', '/brs/', '/brs/']) await visitor.goto(`${path}?ref=${ref}`, { waitUntil: 'networkidle' })

    const { page } = await visit('leader', '/account/#referrals', { expect_status: 200 })
    await rows(page).first().waitFor()
    const listed = (await rows(page).allInnerTexts()).map((row) => row.replace(/\s+/g, ' ').trim()).sort()
    assert.deepEqual(listed, ['Battle reports Page Views: 1', 'Universe Page Views: 1'])
    await page.getByText('Everyone who opens your link counts as yours.').waitFor()

    await page.setViewportSize({ width: 390, height: 844 })
    const [name, type] = await rows(page).first().evaluate((row) => [...row.children].map((cell) => cell.getBoundingClientRect().top))
    assert.ok(type > name, 'on phones the type goes under the page\'s name')
})

test('Universe: Submit structure is beside the title on Locations, Manage structures at the foot', async ({ visit }) => {
    const { page } = await visit('admin', '/universe/', { expect_status: 200 })
    const add = page.locator('.page-heading').getByRole('button', { name: 'Submit structure' })
    await add.waitFor()
    await page.locator('.page-foot').getByRole('link', { name: 'Manage structures' }).waitFor()

    await page.getByRole('tab', { name: 'Timers' }).click()
    await add.waitFor({ state: 'hidden' })
    await page.getByRole('tab', { name: 'Locations' }).click()
    await add.click()
    await page.getByRole('dialog').getByRole('heading', { name: 'Submit structure' }).waitFor()
})

test('Universe on a phone: the bar goes with its button on the other tabs @phone', async ({ visit }) => {
    const { page } = await visit('admin', '/universe/', { width: 'phone', expect_status: 200 })
    const bar = page.getByRole('region', { name: 'Page actions' })
    await bar.getByRole('button', { name: 'Submit structure' }).waitFor()
    await page.getByRole('tab', { name: 'Structures' }).click()
    await bar.waitFor({ state: 'hidden' })
    await page.getByRole('tab', { name: 'Locations' }).click()
    await bar.getByRole('button', { name: 'Submit structure' }).waitFor()
})

const ADMIN_REPORT = '/brs/e2ebradm/'

test('battle reports list yours first, then everyone else\'s', async ({ visit }) => {
    const { page } = await visit('member', '/brs/', { expect_status: 200 })
    const sections = await page.locator('main section').filter({ has: page.locator('.brs-list') }).allInnerTexts()
    assert.match(sections[0], /^Yours\s[\s\S]*Siseide roam/i)
    assert.match(sections[1], /^Everyone else's\s[\s\S]*Rifters on the Amamake gate/i)
    assert.doesNotMatch(sections[1], /Siseide roam/i)
    await page.locator('.page-heading').getByRole('link', { name: 'Create report' }).waitFor()
}, { read_only: true })

test('renaming a battle report from the foot of its page changes the title', async ({ visit }) => {
    const { page } = await visit('admin', ADMIN_REPORT, { expect_status: 200 })
    const title = page.getByRole('heading', { level: 1 })
    assert.match(await title.innerText(), /Rifters on the Amamake gate/i)

    await page.locator('.page-foot').getByRole('button', { name: 'Edit' }).click()
    const dialog = page.getByRole('dialog').filter({ visible: true })
    await dialog.getByLabel('Title').fill('Rifters at the Dal gate')
    await dialog.getByRole('button', { name: 'Save' }).click()
    await title.filter({ hasText: 'Rifters at the Dal gate' }).waitFor()
    assert.equal(await share(page).count(), 1)
})
