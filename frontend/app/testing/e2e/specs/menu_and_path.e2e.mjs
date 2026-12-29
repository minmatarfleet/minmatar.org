// The section lit in the menu is the one the path at the top starts with, and
// the path uses page names, open tab included (#4122).
import { assert, test } from '../harness.mjs'

const PAGES = [
    ['/industry/loyalty/buy/', ['Market', 'Loyalty Points', 'Buy LP']],
    ['/dscan/', ['Universe', 'D-scan']],
    ['/intel/combatlog/', ['Universe', 'Tools', 'Combat log analyzer']],
    ['/intel/affiliations/', ['Universe', 'Tools', 'Affiliations']],
    ['/assets/', ['Ships', 'Assets']],
    ['/brand/', ['Alliance', 'Branding']],
    ['/guides/', ['Learning', 'Guides']],
    ['/alliance/campaigns/auga-yc128/', ['Alliance', 'Auga Siege Report · YC128']],
    ['/learning/skillplans/', ['Learning', 'Skill plans']],
    ['/market/freight/contracts/', ['Market', 'Freight', 'Contracts']],
    ['/market/buyback/buy/', ['Market', 'Buyback', 'Buy']],
    ['/industry/products/?tab=materials', ['Industry', 'Supply Chain', 'Materials']],
    ['/fleets/history/', ['Fleets', 'Fleet History']],
]
const LIT = { Market: '/market/', Universe: '/universe/', Ships: '/ships/', Alliance: '/alliance/', Learning: '/learning/', Industry: '/industry/', Fleets: '/fleets/upcoming/' }

for (const [path, names] of PAGES) test(`the menu and the path agree on ${path}`, async ({ visit }) => {
    const { page } = await visit('admin', path, { expect_status: 200 })
    const lit = await page.locator('header.neocom a.neocom-button.active').evaluateAll((links) => links.map((link) => link.getAttribute('href')))
    assert.deepEqual(lit, [LIT[names[0]]])
    const crumbs = await page.locator('ol.crumbs > li').evaluateAll((items) =>
        items.map((item) => (item.querySelector('button, a') ?? item).textContent.replace(/\s+/g, ' ').trim()))
    assert.deepEqual(crumbs, names)
}, { read_only: true })
