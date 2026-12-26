import { experimental_AstroContainer as AstroContainer } from 'astro/container'
import { describe, expect, test } from 'vitest'

import ProvidenceCampaign from '@components/blocks/campaigns/providence/ProvidenceCampaign.astro'
import ScaldingPassCampaign from '@components/blocks/campaigns/scalding-pass/ScaldingPassCampaign.astro'
import CampaignRosterPanels from '@components/blocks/CampaignRosterPanels.astro'
import CampaignCorporationStats from '@components/blocks/CampaignCorporationStats.astro'
import { fleets_label } from '@/data/campaigns/format'

// Issue #3421: campaign pages and reports crawl findings.

async function render(component: any, props: Record<string, unknown> = {}) {
    const container = await AstroContainer.create()
    return container.renderToString(component, { props })
}

const corporation = (corporation_id: number | null, corporation_name: string) => ({
    corporation_id,
    corporation_name,
    pilots: 1,
    active_pilots: 1,
    last_active_day: null,
    kills: 0,
    losses: 0,
    isk_destroyed: 0,
    fleets_attended: 0,
    sites: 0,
    complexes: 0,
})

describe('campaign reports', () => {
    test('says "1 fleet", not "1 fleets"', () => {
        expect(fleets_label(1)).toBe('1 fleet')
        expect(fleets_label(0)).toBe('0 fleets')
        expect(fleets_label(1204)).toBe('1,204 fleets')
    })

    test('Providence headlines run in date order without an empty Reddit line', async () => {
        const html = await render(ProvidenceCampaign)
        const dates = [...html.matchAll(/<time datetime="(\d{4}-\d{2}-\d{2})"/g)].map(match => match[1])
        expect(dates.length).toBeGreaterThan(1)
        expect(dates).toEqual([...dates].sort())
        expect(html).not.toContain('er-headline-card__reddit')
        expect(html).not.toMatch(/>1 fleets</)
    })

    test('report footers give the publication date', async () => {
        const html = await render(ProvidenceCampaign)
        expect(html).toContain('Published July 2026')
    })

    test('a headline with no view count drops the dash', async () => {
        const html = await render(ScaldingPassCampaign)
        expect(html).toContain('30 comments')
        expect(html).not.toMatch(/comments<\/span>\s*<span aria-hidden="true">·<\/span>\s*<span>—<\/span>/)
    })
})

describe('campaign roster', () => {
    const roster = {
        pilots: [{ user_id: 1 }, { user_id: 2 }],
        corporations: [corporation(98000001, 'Named Corp'), corporation(98000002, ''), corporation(null, '')],
        coverage: [],
        by_timezone: [{ bracket: 'EUTZ', pilots: 2 }, { bracket: 'USTZ', pilots: 1 }],
    }

    test('a corporation without a name is not called "No primary character"', async () => {
        const html = await render(CampaignRosterPanels, { roster })
        expect(html).toContain('Named Corp')
        expect(html.match(/Unknown corporation/g)).toHaveLength(1)
        expect(html.match(/No primary character/g)).toHaveLength(1)
    })

    test('explains why the timezone counts add up to more than the pilots', async () => {
        const html = await render(CampaignRosterPanels, { roster })
        expect(html).toContain('A pilot who plays in more than one timezone counts in each.')
    })
})

test('every corporation figure sits under its own heading, with no enlisted characters column', async () => {
    const html = await render(CampaignCorporationStats, {
        corporations: [{ ...corporation(98726134, 'Rattini Tribe'), kills: 612, losses: 188, complexes: 96, fleets_attended: 301 }],
    })
    const cell = (label: string) => html.match(new RegExp(`data-label="${label}"[^>]*>([^<]*)<`))?.[1]?.trim()
    expect(cell('Kills')).toBe('612')
    expect(cell('Losses')).toBe('188')
    expect(cell('Complexes')).toBe('96')
    expect(cell('Fleets')).toBe('301')
    expect(html).not.toContain('data-label="Characters"')
    expect(html.match(/role="columnheader"/g)?.length).toBe(html.match(/role="cell"/g)?.length)
})
