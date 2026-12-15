import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { expect, test } from 'vitest'
import CampaignBattlesTable from '@components/blocks/CampaignBattlesTable.astro'
import CampaignBattleRows from '@components/blocks/CampaignBattleRows.astro'
import { battle_feed, battle_npsi, battle_third_party, battles_kills } from '../../../rust/fixtures/features/campaigns'

async function render(component: any, props: Record<string, unknown>) {
    const container = await AstroContainer.create()
    return await container.renderToString(component, { props })
}

test('an NPSI battle shows the purple NPSI tag followed by our alliance logos', async () => {
    const html = await render(CampaignBattlesTable, { battles: [battle_npsi] })
    const groups = html.slice(html.indexOf('campaign-battles-groups'))
    expect(groups).toContain('title="Our side was mostly pilots outside our alliances"')
    expect(groups.indexOf('>NPSI<')).toBeGreaterThan(-1)
    expect(groups.indexOf('>NPSI<')).toBeLessThan(groups.indexOf('campaign-alliance-logos'))
    expect(html).toContain('var(--militia-purple)')
    // The phone layout's copy beside the system name.
    expect(html).toContain('campaign-battles-npsi-inline')
})

test('a third party fight says it does not count and is marked for muting', async () => {
    const html = await render(CampaignBattlesTable, { battles: [battle_third_party, battle_feed] })
    expect(html).toContain('Third-party fight · does not apply to totals')
    expect(html.match(/campaign-battles-row--third-party/g)).toHaveLength(1)
    expect(html).not.toContain('>NPSI<')
})

test('kills list with br.evetools links, and each filter has its own empty text', async () => {
    const html = await render(CampaignBattlesTable, { battles: battles_kills, kind: 'kills' })
    expect(html).toContain('aria-label="Kills"')
    expect(html).toContain(battles_kills[0].brtools_url)

    expect(await render(CampaignBattlesTable, { battles: [], kind: 'kills' })).toContain('No kills yet.')
    expect(await render(CampaignBattlesTable, { battles: [] })).toContain('No battles yet.')
})

test('a next page adds a loading row that fetches it on reveal; without one the list ends', async () => {
    const next_url = '/partials/campaign_battles_component?slug=war&#38;kind=kills&#38;offset=25'
    const html = await render(CampaignBattleRows, { battles: battles_kills, kind: 'kills', next_url: '/partials/campaign_battles_component?slug=war&kind=kills&offset=25' })
    expect(html).toContain(`hx-get="${next_url}"`)
    expect(html).toContain('hx-trigger="intersect once"')
    expect(html).toContain('hx-swap="outerHTML"')
    expect(html).toContain('role="status"')
    expect(html).toContain('Loading older kills…')

    const last = await render(CampaignBattleRows, { battles: battles_kills })
    expect(last).not.toContain('role="status"')
    expect(last).not.toContain('hx-get')
})
