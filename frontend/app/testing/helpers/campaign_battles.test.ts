import { afterEach, describe, expect, it, vi } from 'vitest'

import type { CampaignBattle } from '@dtypes/api.minmatar.org'
import { battle_href, brtools_system_links, battle_report_status_text, more_systems_text, remove_report_dialog_call } from '@helpers/campaign_battles'
import {
    add_campaign_battle_report,
    get_campaign_active_pilots,
    get_campaign_battles,
    get_campaign_structure_losses,
    get_campaign_war,
    remove_campaign_battle_report,
} from '@helpers/api.minmatar.org/campaigns'

const t = (key: string) => key

function battle(overrides: Partial<CampaignBattle> = {}): CampaignBattle {
    return {
        source: 'detected',
        report_status: '',
        report_url: '',
        brtools_url: '',
        other_system_names: [],
        ...overrides,
    } as CampaignBattle
}

describe('brtools_system_links', () => {
    const link = (id: number, name: string) => ({ solar_system_id: id, solar_system_name: name, url: `https://br.evetools.org/related/${id}/202611301800` })

    it('lists every system when the battle spread over several', () => {
        const links = [link(1, 'YWS0-Z'), link(2, '5ZXX-K')]
        expect(brtools_system_links(battle({ brtools_links: links }))).toEqual(links)
    })

    it('leaves a one-system battle to the single br.evetools link', () => {
        expect(brtools_system_links(battle({ brtools_links: [link(1, 'YWS0-Z')] }))).toEqual([])
    })

    it('treats a backend without the field as no system links', () => {
        expect(brtools_system_links(battle())).toEqual([])
    })
})

describe('battle_report_status_text', () => {
    it('says nothing for a detected battle', () => {
        expect(battle_report_status_text(battle({ report_status: 'pending' }), t)).toBe('')
    })

    it.each([
        ['pending', 'campaigns.battles.status_pending'],
        ['needs_link', 'campaigns.battles.status_needs_link'],
        ['unavailable', 'campaigns.battles.status_unavailable'],
        ['failed', 'campaigns.battles.status_failed'],
        ['done', ''],
    ])('says what a %s report waits for', (status, expected) => {
        const report = battle({ source: 'report', report_status: status } as Partial<CampaignBattle>)
        expect(battle_report_status_text(report, t)).toBe(expected)
    })

    it('asks to retry a report that did not finish importing', () => {
        const report = battle({ source: 'report', report_status: 'unavailable' } as Partial<CampaignBattle>)
        expect(battle_report_status_text(report, t)).toBe('campaigns.battles.status_unavailable')
    })
})

describe('battle_href and more_systems_text', () => {
    it('links the report first, then br.evetools', () => {
        expect(battle_href(battle({ report_url: 'https://br', brtools_url: 'https://brt' }))).toBe('https://br')
        expect(battle_href(battle({ brtools_url: 'https://brt' }))).toBe('https://brt')
        expect(battle_href(battle())).toBe('')
    })

    it('counts the other systems', () => {
        expect(more_systems_text(battle(), t)).toBe('')
        expect(more_systems_text(battle({ other_system_names: ['A'] }), t)).toBe('campaigns.battles.more_system')
    })
})

describe('remove_report_dialog_call', () => {
    it('names the battle and posts the removal to the partial', () => {
        const call = remove_report_dialog_call(
            battle({ id: 7, solar_system_name: '<Amamake>' } as Partial<CampaignBattle>),
            (key) => (key === 'campaigns.battles.remove_target' ? 'The report for ~NAME' : key),
            '/partials/campaign_battles_component?slug=spw',
            '#campaign-battles',
        )
        const args = JSON.parse(call.slice('show_destructive_confirm('.length, -1))
        // The dialog shows the target as text, so the name needs no escaping.
        expect(args.target).toBe('The report for <Amamake>')
        expect(args.action_label).toBe('campaigns.battles.remove_title')
        expect(args.consequence).toBe('campaigns.battles.remove_confirm')
        expect(args.hx).toEqual({
            method: 'post',
            url: '/partials/campaign_battles_component?slug=spw&op=remove_report&battle_id=7',
            target: '#campaign-battles',
            swap: 'outerHTML',
        })
    })
})

describe('campaign battle API helpers', () => {
    afterEach(() => vi.unstubAllGlobals())

    function stub_fetch(body: unknown = []) {
        const fetch_mock = vi.fn(async () => new Response(JSON.stringify(body), { status: 200 }))
        vi.stubGlobal('fetch', fetch_mock)
        vi.spyOn(console, 'log').mockImplementation(() => {})
        return fetch_mock
    }

    function last_call(fetch_mock: ReturnType<typeof stub_fetch>) {
        return fetch_mock.mock.calls.at(-1) as unknown as [string, RequestInit]
    }

    it('reads the war and the battles', async () => {
        const fetch_mock = stub_fetch({})
        await get_campaign_war('spw')
        expect(last_call(fetch_mock)[0]).toMatch(/\/api\/campaigns\/spw\/war$/)

        await get_campaign_battles('spw', false, 10)
        expect(last_call(fetch_mock)[0]).toMatch(/\/api\/campaigns\/spw\/battles\?limit=10$/)

        await get_campaign_battles('spw', false, 25, { kind: 'battle', third_party: true })
        expect(last_call(fetch_mock)[0]).toMatch(/\/battles\?limit=25&show=all$/)

        await get_campaign_battles('spw', false, 25, { kind: 'kills', offset: 50 })
        expect(last_call(fetch_mock)[0]).toMatch(/\/battles\?limit=25&kind=kills&offset=50$/)
    })

    it('reads the structure losses and the active pilots', async () => {
        const fetch_mock = stub_fetch({})
        await get_campaign_structure_losses('spw')
        expect(last_call(fetch_mock)[0]).toMatch(/\/api\/campaigns\/spw\/structure-losses\?limit=3$/)

        await get_campaign_active_pilots('spw')
        expect(last_call(fetch_mock)[0]).toMatch(/\/api\/campaigns\/spw\/active-pilots$/)
    })

    it('posts a report link and deletes a report', async () => {
        const fetch_mock = stub_fetch({})
        await add_campaign_battle_report('spw', 'token', 'https://br.evetools.org/br/abc')
        let [url, init] = last_call(fetch_mock)
        expect(url).toMatch(/\/api\/campaigns\/spw\/battles\/reports$/)
        expect(init.method).toBe('POST')
        expect(JSON.parse(init.body as string)).toEqual({ url: 'https://br.evetools.org/br/abc' })

        await remove_campaign_battle_report('spw', 'token', 7)
        ;[url, init] = last_call(fetch_mock)
        expect(url).toMatch(/\/api\/campaigns\/spw\/battles\/7$/)
        expect(init.method).toBe('DELETE')
    })
})
