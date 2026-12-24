import { assert, test } from '../harness.mjs'

// Seeded by backend/app/management/commands/_idle_assets.py.
const IDLE = '/assets/'
const EVERYTHING = '/assets/everything/'
const CORPORATION = '/assets/corporation/'
const ALLIANCE = '/assets/alliance/'
const SETTINGS = '/assets/settings/'
const EXPORTS = '/market/freight/exports/'

/** For the pull request: `E2E_SHOTS=/tmp/shots`. */
const shot = async (page, name) => {
    if (process.env.E2E_SHOTS) {
        await page.waitForTimeout(600)
        await page.screenshot({ path: `${process.env.E2E_SHOTS}/assets-${name}.png`, animations: 'disabled', fullPage: true })
    }
}

const fits = async (page) => {
    const [content, screen] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth])
    assert.ok(content <= screen, `the page is ${content}px wide on a ${screen}px screen`)
}

for (const width of ['desktop', 'phone']) {
    test(`Assets: what to bring, what we need and what is left (${width})`, async ({ visit }) => {
        const { page } = await visit('hoarder', IDLE, { width })
        const bring = page.getByRole('region', { name: 'Bring them to the fight' })
        assert.deepEqual(await bring.getByRole('heading', { level: 3 }).allTextContents(), ['Revelation', '2 Typhoons', '4 Rifters'])
        // On a phone the first card is open and the rest are closed.
        assert.equal(await bring.getByRole('link', { name: 'Plan the jump' }).isVisible(), true)
        assert.equal(await bring.getByRole('link', { name: 'Send by freight' }).first().isVisible(), width === 'desktop')
        await page.getByText('In asset safety').waitFor()
        assert.equal(await page.getByText('Aeon').count(), 0, 'supercarriers are only under Everything')
        await shot(page, `${width}-idle`)
        await fits(page)
        if (width === 'phone') {
            await bring.getByRole('button', { name: 'How to move 2 Typhoons' }).click()
            await bring.getByRole('link', { name: 'Send by freight' }).first().waitFor()
        }

        await page.getByRole('button', { name: /^Sell all for/ }).click()
        await page.getByRole('heading', { name: 'Contract it to Fleet Commander' }).waitFor()
        await shot(page, `${width}-contract`)
    })

    test(`Assets: every ship by place (${width})`, async ({ visit }) => {
        const { page } = await visit('hoarder', EVERYTHING, { width })
        const find = page.getByRole('searchbox', { name: 'Find a ship or a place' })
        await page.getByRole('button', { name: 'Hek', exact: true }).click()
        await page.locator('.assets-hangar__kinds').getByText('Stabber').first().waitFor()
        await shot(page, `${width}-everything`)
        await fits(page)
        await find.fill('aeon')
        await page.getByRole('button', { name: 'Hek', exact: true }).waitFor({ state: 'hidden' })
        assert.equal(await page.getByRole('button', { name: 'A structure we can’t read' }).isVisible(), true)
    })
}

test('Assets: keep mine to myself is saved', async ({ visit }) => {
    const { page } = await visit('hoarder', IDLE, { width: 'desktop' })
    await page.getByRole('button', { name: 'Who sees my assets?' }).click()
    const box = page.getByRole('checkbox', { name: /Keep mine to myself/ })
    await box.waitFor({ state: 'attached' })
    await shot(page, 'who')
    const saved = page.waitForResponse(/assets_privacy_component/)
    await page.getByText('Keep mine to myself').click()
    assert.equal((await saved).status(), 200)

    const { page: again } = await visit('hoarder', IDLE, { width: 'desktop' })
    await again.getByRole('button', { name: 'Who sees my assets?' }).click()
    assert.equal(await again.getByRole('checkbox', { name: /Keep mine to myself/ }).isChecked(), true)
})

test('Assets: nobody else gets in, by the page or by the partial', async ({ visit }) => {
    const { page } = await visit('member', '/')
    for (const path of [IDLE, EVERYTHING, CORPORATION, ALLIANCE, SETTINGS]) assert.equal((await page.request.get(path)).status(), 403)
    for (const partial of ['assets_component/?tab=everything', 'assets_component/?tab=alliance', 'assets_pilots_component/?scope=alliance&view=capitals', 'assets_organizers_component/']) {
        const body = await (await page.request.get(`/partials/${partial}`)).text()
        assert.doesNotMatch(body, /id="assets" class|Hoarder|Stasher|Revelation/, partial)
    }
    assert.equal(await page.locator('a[href*="/assets/"]').count(), 0, 'nothing links to a hidden page')
})

for (const width of ['desktop', 'phone']) {
    test(`Assets: an organizer asks the pilots in one place (${width})`, async ({ visit }) => {
        const { page } = await visit('hoarder', ALLIANCE, { width })
        await page.getByRole('heading', { name: /capitals haven’t flown in 90 days/ }).waitFor()
        await page.getByRole('button', { name: 'Frarn', exact: true }).click()
        await page.getByText('Keeper Pilot').first().waitFor()
        await shot(page, `${width}-alliance`)
        await fits(page)
        // Each width asks another pilot: nobody is asked twice in a month.
        const name = width === 'desktop' ? 'Keeper' : 'Stasher'
        for (const box of await page.locator('.assets-pilots input:checked').all()) await box.dispatchEvent('click')
        await page.getByRole('checkbox', { name: new RegExp(`^Ask ${name} Pilot`) }).dispatchEvent('click')
        await page.getByRole('button', { name: 'Ask 1 pilot', exact: true }).click()
        await page.getByRole('heading', { name: 'Ask 1 pilot in Frarn' }).waitFor()
        await shot(page, `${width}-ask`)
        await page.getByRole('button', { name: 'Send on Discord' }).click()
        await page.getByText('1 pilot asked.').waitFor()
        await page.locator('.assets-pilots li', { hasText: `${name} Pilot` }).getByText('Asked', { exact: true }).waitFor()
        await shot(page, `${width}-asked`)
    })

    test(`Assets: doctrine ships, items and one corporation (${width})`, async ({ visit }) => {
        const { page } = await visit('hoarder', `${ALLIANCE}?view=doctrine-ships`, { width })
        await page.getByRole('button', { name: 'Typhoon', exact: true }).click()
        await page.getByText('1 in Dal').first().waitFor()
        await shot(page, `${width}-doctrine`)
        await fits(page)
        await page.goto(new URL(`${ALLIANCE}?view=items`, page.url()).href)
        await page.getByRole('button', { name: 'Heavy Energy Neutralizer II' }).click()
        await page.getByRole('button', { name: 'Ask 3 pilots for 58' }).waitFor()
        await shot(page, `${width}-items`)
        await fits(page)
        await page.goto(new URL(CORPORATION, page.url()).href)
        await page.getByRole('heading', { name: /of our \d+ capitals/ }).waitFor()
        await shot(page, `${width}-corporation`)
        await fits(page)
    })
}

test('Assets: the pilot answers what they are asked', async ({ visit }) => {
    const { page } = await visit('hoarder', IDLE, { width: 'desktop' })
    const asked = page.getByRole('region', { name: 'Asked of you' })
    await asked.getByRole('heading', { name: 'Can you bring your Revelation to staging?' }).waitFor()
    await asked.getByRole('button', { name: 'I’ll move it' }).click()
    await page.getByText('Thanks. Fleet Commander sees your answer.').waitFor()
    await page.reload()
    assert.equal(await page.getByRole('region', { name: 'Asked of you' }).count(), 0)
})

test('Assets: a superuser adds and removes an organizer', async ({ visit }) => {
    const { page } = await visit('hoarder', SETTINGS, { width: 'desktop' })
    await page.getByText('Stasher Pilot').waitFor()
    const name = page.getByRole('textbox', { name: 'Pilot name' })
    await name.fill('Nobody At All')
    await page.getByRole('button', { name: 'Add', exact: true }).click()
    await page.getByText('No pilot of ours has a main with that name.').waitFor()
    await name.fill('keeper pilot')
    await page.getByRole('button', { name: 'Add', exact: true }).click()
    const row = page.locator('.assets-settings li', { hasText: 'Keeper Pilot' })
    await row.waitFor()
    await shot(page, 'settings')
    await row.getByRole('button').click()
    await page.getByRole('dialog').getByRole('button', { name: 'Remove' }).click()
    await row.waitFor({ state: 'detached' })
    assert.equal(await page.getByText('Stasher Pilot').isVisible(), true)
})

test('Assets: a freighter pilot buys a hangar, and its pilot says yes', async ({ visit }) => {
    // Any superuser is a freighter pilot too; the seed's offer of the organizer's is in Rens.
    const { page } = await visit('hoarder', IDLE)
    await page.getByRole('button', { name: 'See the offer' }).click()
    await page.getByRole('heading', { name: 'Sell your Rens hangar' }).waitFor()
    await shot(page, 'desktop-sell')
    await page.locator('.assets-sell').getByText('Stabber').click()
    await page.getByRole('button', { name: 'Sell 2 ships' }).click()
    await page.getByRole('heading', { name: 'Contract it to Stasher Pilot' }).waitFor()
    await page.getByText('Waiting for your contract').waitFor()
    await shot(page, 'desktop-sale')
    await page.goto(page.url())
    await page.getByRole('button', { name: 'Contract it', exact: true }).waitFor()
    await shot(page, 'desktop-sold')
})

for (const width of ['desktop', 'phone']) {
    test(`Exports: offer, who sells, and stop (${width})`, async ({ visit }) => {
        const { page } = await visit('hoarder', EXPORTS, { width })
        await page.getByText('Boundless Creation Factory').first().waitFor({ state: 'attached' })
        await shot(page, `${width}-exports`)
        await fits(page)
        await page.getByRole('button', { name: /^Make an offer, Hek/ }).click()
        await page.getByRole('heading', { name: 'Buy hangars in Hek' }).waitFor()
        await page.getByLabel('Spend up to, ISK').fill('500000000')
        await shot(page, `${width}-exports-offer`)
        await page.getByRole('button', { name: 'Offer it to 5 pilots' }).click()
        await page.getByRole('heading', { name: 'Your offer in Hek' }).waitFor()
        await page.getByText('Nobody has said yes yet').waitFor()
        await shot(page, `${width}-exports-new`)
        await page.getByRole('button', { name: 'Stop buying' }).click()
        await page.getByRole('dialog').getByRole('button', { name: 'Stop buying' }).click()
        await page.getByText('85% of Jita, over').waitFor()
        await fits(page)
    })
}

test('Exports: the hauler sees who said yes', async ({ visit }) => {
    const { page } = await visit('hoarder', EXPORTS)
    await page.getByRole('link', { name: 'Frarn' }).click()
    await page.getByRole('heading', { name: '2 of 5 pilots are selling' }).waitFor()
    await page.getByRole('row', { name: /Hangar 1 Pilot.*Contract ready/ }).waitFor()
    await shot(page, 'desktop-exports-run')
    await fits(page)
    await page.setViewportSize({ width: 390, height: 844 })
    await shot(page, 'phone-exports-run')
})
