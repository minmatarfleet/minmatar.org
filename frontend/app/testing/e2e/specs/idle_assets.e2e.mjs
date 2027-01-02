import { assert, test } from '../harness.mjs'

// Seeded by backend/app/management/commands/_idle_assets.py.
const MINE = '/assets/'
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

/** The line of a group; a phone and a desktop show the same ones. */
const line = (page, name) => page.locator('#assets-list').getByRole('button', { name })

for (const width of ['desktop', 'phone']) {
    test(`Assets: every ship over all my characters (${width})`, async ({ visit }) => {
        const { page } = await visit('hoarder', MINE, { width })
        await page.getByRole('link', { name: /^All ships [\d.]+[KMBT] ISK$/ }).waitFor()
        await page.locator('#assets-list').getByText('Hoarder Scout').waitFor()
        await line(page, /^Hoarder Alt/).click()
        const ships = page.locator('#assets-list')
        await ships.getByText('Rifter').first().waitFor()
        assert.equal(await page.locator('.assets-ship__lead').first().evaluate((lead) => getComputedStyle(lead).display), width === 'desktop' ? 'flex' : 'contents', 'the ships come with their styles')
        assert.equal(await ships.getByText('Revelation', { exact: true }).count(), 1)
        await shot(page, `${width}-mine`)
        await fits(page)

        // One search over characters, ships and places loads only the list, and the address follows.
        assert.equal(await page.getByRole('radio').count(), 0)
        const find = page.getByRole('searchbox', { name: /^Find/ })
        await find.fill('drake')
        await page.waitForURL(/find=drake/)
        await line(page, /^Hoarder Alt/).waitFor({ state: 'detached' })
        await line(page, /^Hoarder Pilot/).waitFor()
        assert.equal(await page.locator('.assets-reasons').isVisible(), false)
        await shot(page, `${width}-search`)
        await page.reload()
        await line(page, /^Hoarder Pilot/).click()
        await ships.getByText('Drake').first().waitFor()
        await ships.getByText('Can’t fly it').first().waitFor()
        await fits(page)

        // The reasons keep up with the list, and stay on the page while one is picked.
        await find.fill('')
        await page.waitForURL((url) => url.search === '')
        await page.getByRole('link', { name: /Can’t fly it/ }).click()
        await page.waitForURL(/\?reason=cannot_fly/)
        await find.fill('stabber')
        await page.getByText('Nothing matches “stabber”').waitFor()
        assert.equal(await page.getByRole('link', { name: /Can’t fly it/ }).isVisible(), true)
    })

    test(`Assets: ships in the wrong place, and how to move them (${width})`, async ({ visit }) => {
        const { page } = await visit('hoarder', MINE, { width })
        await page.getByRole('link', { name: /Wrong place/ }).click()
        const bring = page.getByRole('table', { name: 'Wrong place' })
        await bring.getByRole('link', { name: 'Haul it' }).first().waitFor()
        assert.equal(await bring.getByRole('link', { name: 'Plan the jump' }).count(), 2)
        await shot(page, `${width}-wrong-place`)
        await fits(page)
        await page.getByRole('link', { name: /^All ships/ }).click()
        await line(page, /^Hoarder Pilot/).waitFor()
    })

    test(`Assets: items we need, and the contract (${width})`, async ({ visit }) => {
        const { page } = await visit('hoarder', MINE, { width })
        await page.getByRole('button', { name: /^Sell all for/ }).click()
        await page.getByRole('heading', { name: 'Contract it to Fleet Commander' }).waitFor()
        await shot(page, `${width}-contract`)
    })
}

test('Assets: keep mine to myself is saved', async ({ visit }) => {
    const { page } = await visit('hoarder', MINE, { width: 'desktop' })
    await page.getByRole('button', { name: 'Who sees your assets?' }).click()
    const box = page.getByRole('checkbox', { name: /Keep mine to myself/ })
    await box.waitFor({ state: 'attached' })
    await shot(page, 'who')
    const saved = page.waitForResponse(/assets_privacy_component/)
    await page.getByText('Keep mine to myself').click()
    assert.equal((await saved).status(), 200)
    await page.getByRole('status').getByText('Your assets are private').waitFor()

    const { page: again } = await visit('hoarder', MINE, { width: 'desktop' })
    await again.getByRole('button', { name: 'Who sees your assets?' }).click()
    assert.equal(await again.getByRole('checkbox', { name: /Keep mine to myself/ }).isChecked(), true)
})

test('Assets: nobody else gets in, by the page or by the partial', async ({ visit }) => {
    const { page } = await visit('member', '/')
    for (const path of [MINE, CORPORATION, ALLIANCE, SETTINGS]) assert.equal((await page.request.get(path)).status(), 403)
    for (const partial of ['assets_component/?tab=mine', 'assets_component/?tab=alliance', 'assets_groups_component/?tab=alliance&find=pilot', 'assets_ships_component/?tab=alliance&find=revelation&key=1', 'assets_pilots_component/?tab=alliance&find=revelation&key=1', 'assets_organizers_component/']) {
        const body = await (await page.request.get(`/partials/${partial}`)).text()
        assert.doesNotMatch(body, /id="assets" class|Hoarder|Stasher|Revelation/, partial)
    }
    assert.equal(await page.locator('a[href*="/assets/"]').count(), 0, 'nothing links to a hidden page')
})

for (const width of ['desktop', 'phone']) {
    test(`Assets: an executor finds who has a ship, and asks (${width})`, async ({ visit }) => {
        const { page } = await visit('hoarder', ALLIANCE, { width })
        await page.locator('#assets-list').getByRole('link', { name: /E2E Hoarders/ }).waitFor()
        await page.getByRole('searchbox', { name: /^Find/ }).fill('revelation')
        // Each width asks another pilot: nobody is asked twice in a month.
        const name = width === 'desktop' ? 'Keeper' : 'Stasher'
        await line(page, new RegExp(`^${name} Pilot`)).click()
        await page.locator('#assets-list').getByText('Revelation', { exact: true }).first().waitFor()
        assert.equal(await page.locator('#assets-list').getByText('Typhoon', { exact: true }).count(), 0)
        await shot(page, `${width}-alliance-ship`)
        await fits(page)
        await page.getByRole('button', { name: /^Ask about \d+ idle ships?$/ }).click()
        await page.getByRole('checkbox', { name: new RegExp(`^Ask ${name} Pilot`) }).waitFor({ state: 'attached' })
        const ticked = page.locator('.assets-pilots input:checked')
        while (await ticked.count()) await ticked.first().dispatchEvent('click')
        await page.getByRole('checkbox', { name: new RegExp(`^Ask ${name} Pilot`) }).dispatchEvent('click')
        const about = width === 'desktop' ? 'Ask about 2 ships' : 'Ask about 1 ship'
        await page.getByRole('button', { name: about, exact: true }).click()
        await page.getByRole('heading', { name: about, exact: true }).waitFor()
        await shot(page, `${width}-ask`)
        await page.getByRole('button', { name: 'Send on Discord' }).click()
        await page.getByRole('status').getByText('1 pilot asked').waitFor()
        await page.locator('.assets-pilots li', { hasText: `${name} Pilot` }).getByText('Asked', { exact: true }).waitFor()
        await shot(page, `${width}-asked`)
        await fits(page)
    })

    test(`Assets: from the alliance to one corporation and its pilots (${width})`, async ({ visit }) => {
        const { page } = await visit('hoarder', ALLIANCE, { width })
        await page.locator('#assets-list').getByRole('link', { name: /E2E Hoarders/ }).waitFor()
        await shot(page, `${width}-alliance`)
        await fits(page)
        await page.locator('#assets-list').getByRole('link', { name: /E2E Hoarders/ }).click()
        await page.getByRole('heading', { name: 'E2E Hoarders' }).waitFor()
        await line(page, /^Stasher Pilot/).click()
        await page.locator('#assets-list').getByText('Typhoon').first().waitFor()
        await shot(page, `${width}-corporation`)
        await fits(page)
        await page.goto(new URL(CORPORATION, page.url()).href)
        await line(page, /^Stasher Pilot/).waitFor()
        await page.getByRole('link', { name: 'Items our orders need' }).click()
        await page.getByRole('button', { name: 'Heavy Energy Neutralizer II' }).click()
        // How many depends on whether "Keep mine to myself" ran first; this test runs without it too.
        await page.getByRole('button', { name: /^Ask \d+ pilots for \d+$/ }).waitFor()
        await shot(page, `${width}-items`)
        await fits(page)
    })
}

test('Assets: the pilot answers what they are asked', async ({ visit }) => {
    const { page } = await visit('hoarder', MINE, { width: 'desktop' })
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
    await page.getByRole('status').getByText('keeper pilot added').waitFor()
    await shot(page, 'settings')
    await row.getByRole('button').click()
    await page.getByRole('dialog').getByRole('button', { name: 'Remove' }).click()
    await row.waitFor({ state: 'detached' })
    await page.getByRole('status').getByText('Keeper Pilot removed').waitFor()
    assert.equal(await page.getByText('Stasher Pilot').isVisible(), true)
})

test('Assets: a freighter pilot buys a hangar, and its pilot says yes', async ({ visit }) => {
    // Any superuser is a freighter pilot too; the seed's offer of the organizer's is in Rens.
    const { page } = await visit('hoarder', MINE)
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
        await page.getByRole('status').getByText('Offer posted').waitFor()
        await page.getByText('Nobody has said yes yet').waitFor()
        await shot(page, `${width}-exports-new`)
        await page.getByRole('button', { name: 'Stop buying' }).click()
        await page.getByRole('dialog').getByRole('button', { name: 'Stop buying' }).click()
        await page.getByText('85% of Jita, over').waitFor()
        await page.getByRole('status').getByText('Offer stopped').waitFor()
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
