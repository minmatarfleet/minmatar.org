import { describe, expect, it } from 'vitest'

import type { CampaignListItem } from '@dtypes/api.minmatar.org'
import { campaign_has_ended, group_campaigns } from '@helpers/fetching/campaigns'

// Issue #3408: a campaign past its end kept the live card and the current week.
const NOW = new Date('2026-12-05T12:00:00Z')

const campaign = (slug:string, status:string, end_at:string) => ({
    id: 1,
    slug,
    name: slug,
    short_code: slug.toUpperCase(),
    status,
    start_at: '2026-10-09T11:00:00Z',
    end_at,
}) as CampaignListItem

describe('finished campaigns', () => {
    it('counts completed and archived campaigns as over', () => {
        expect(campaign_has_ended(campaign('a', 'completed', '2026-11-29T11:00:00Z'), NOW)).toBe(true)
        expect(campaign_has_ended(campaign('b', 'archived', '2026-11-29T11:00:00Z'), NOW)).toBe(true)
    })

    it('counts a live campaign past its end as over before the lifecycle task marks it', () => {
        expect(campaign_has_ended(campaign('c', 'active', '2026-11-29T11:00:00Z'), NOW)).toBe(true)
        expect(campaign_has_ended(campaign('d', 'active', '2026-12-20T11:00:00Z'), NOW)).toBe(false)
    })

    it('never counts a campaign that has not opened as over', () => {
        expect(campaign_has_ended(campaign('e', 'scheduled', '2026-11-29T11:00:00Z'), NOW)).toBe(false)
    })

    it('lists a campaign past its end with the past campaigns', () => {
        const groups = group_campaigns([
            campaign('aldodan', 'active', '2026-11-29T11:00:00Z'),
            campaign('running', 'active', '2026-12-20T11:00:00Z'),
            campaign('done', 'completed', '2026-11-01T11:00:00Z'),
        ], NOW)

        expect(groups.live.map(row => row.slug)).toEqual(['running'])
        expect(groups.past.map(row => row.slug)).toEqual(['aldodan', 'done'])
    })
})
