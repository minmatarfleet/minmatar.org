import { describe, expect, it } from 'vitest'

import type { CampaignFeatures, CampaignStructure } from '@dtypes/api.minmatar.org'
import { campaign_tabs, features_on, sort_campaign_structures } from '@helpers/campaign_features'

const ALL_TODAY: CampaignFeatures = {
    weekly_progress: true,
    structures: false,
    timers: false,
    theater: true,
    fleets: true,
    destruction: false,
    pilots: true,
    projects: true,
}

describe('campaign tabs', () => {
    it('shows the public only Overview and Battles', () => {
        const features = { ...ALL_TODAY, destruction: true, structures: true, timers: true }
        expect(campaign_tabs({ kind: 'strategic', features, has_systems: true, can_manage: false, is_public: true }))
            .toEqual(['overview', 'battles'])
    })

    it('shows the public Battles only when the campaign has them and has started', () => {
        const options = { kind: 'faction_warfare' as const, has_systems: true, can_manage: false, is_public: true }
        expect(campaign_tabs({ ...options, features: ALL_TODAY })).toEqual(['overview'])
        expect(campaign_tabs({ ...options, features: { ...ALL_TODAY, destruction: true }, before_start: true })).toEqual(['overview'])
    })

    it('keeps the tabs an existing faction warfare campaign shows today', () => {
        expect(campaign_tabs({ kind: 'faction_warfare', features: ALL_TODAY, has_systems: true, can_manage: false }))
            .toEqual(['overview', 'systems', 'fleets', 'people', 'activity', 'pilots', 'projects', 'you'])
    })

    it('keeps the tabs an existing strategic campaign shows today', () => {
        const features = { ...ALL_TODAY, structures: true }
        expect(campaign_tabs({ kind: 'strategic', features, has_systems: false, can_manage: true }))
            .toEqual(['overview', 'structures', 'fleets', 'people', 'activity', 'pilots', 'projects', 'settings'])
    })

    it('gives the strategic preset its structure campaign tabs', () => {
        const features: CampaignFeatures = {
            weekly_progress: false,
            structures: true,
            timers: true,
            theater: false,
            fleets: true,
            destruction: true,
            pilots: false,
            projects: false,
        }
        expect(campaign_tabs({ kind: 'strategic', features, has_systems: true, can_manage: true }))
            .toEqual(['overview', 'structures', 'timers', 'fleets', 'people', 'battles', 'settings'])
        expect(features_on(features)).toBe(4)
    })

    it('keeps the activity feed next to battles on a faction warfare campaign', () => {
        const features = { ...ALL_TODAY, destruction: true }
        expect(campaign_tabs({ kind: 'faction_warfare', features, has_systems: true, can_manage: false }))
            .toContain('activity')
    })

    it('gives role holders a Roles tab and managers Roles inside Settings', () => {
        const features = { ...ALL_TODAY }
        expect(campaign_tabs({ kind: 'strategic', features, has_systems: false, can_manage: false, has_roles: true }))
            .toContain('roles')
        expect(campaign_tabs({ kind: 'strategic', features, has_systems: false, can_manage: true, has_roles: true }))
            .not.toContain('roles')
    })
})

describe('campaign structure order', () => {
    const row = (name: string, status: CampaignStructure['status'], timer_at: string | null = null, destroyed_at: string | null = null) =>
        ({ name, status, timer_at, destroyed_at } as CampaignStructure)

    it('puts reinforced by next timer first, anchored next, destroyed last', () => {
        const sorted = sort_campaign_structures([
            row('Dead', 'destroyed', null, '2026-01-02T00:00:00Z'),
            row('Calm', 'anchored'),
            row('Later', 'reinforced', '2026-01-05T00:00:00Z'),
            row('Sooner', 'reinforced', '2026-01-04T00:00:00Z'),
        ])
        expect(sorted.map((structure) => structure.name)).toEqual(['Sooner', 'Later', 'Calm', 'Dead'])
    })
})

describe('campaign roles tab', () => {
    const features = { structures: true, timers: true, fleets: true, theater: false, destruction: true, pilots: false, projects: false }

    it('gives a role holder in the coordinator view the public base, their shared tabs and Roles', () => {
        expect(campaign_tabs({ kind: 'strategic', features: features as never, has_systems: false, can_manage: false, coordinator_scopes: ['fleets'], has_roles: true }))
            .toEqual(['overview', 'fleets', 'battles', 'roles'])
    })

    it('gives the Discord tab only to those who link their own server', () => {
        // An IT role holder reads nothing of the plan but connects Discord.
        expect(campaign_tabs({ kind: 'strategic', features: features as never, has_systems: false, can_manage: false, coordinator_scopes: [], has_roles: true, can_link_discord: true }))
            .toEqual(['overview', 'battles', 'roles', 'discord'])
    })

    it('gives an invited coordinator from outside the alliance Overview and Battles with what is shared', () => {
        expect(campaign_tabs({ kind: 'strategic', features: features as never, has_systems: true, can_manage: false, coordinator_scopes: ['sides', 'structures', 'timers', 'fleets'], has_roles: true, can_link_discord: true }))
            .toEqual(['overview', 'structures', 'timers', 'fleets', 'battles', 'roles', 'discord'])
    })

    it('keeps Battles from a coordinator before the campaign starts, as from everyone', () => {
        expect(campaign_tabs({ kind: 'strategic', features: features as never, has_systems: false, can_manage: false, before_start: true, coordinator_scopes: ['structures'] }))
            .toEqual(['overview', 'structures'])
    })

    it('keeps the member tabs for an alliance member who holds a campaign role', () => {
        const fc = campaign_tabs({ kind: 'faction_warfare', features: ALL_TODAY, has_systems: true, can_manage: false, coordinator_scopes: ['structures', 'timers', 'fleets', 'fittings'], reads_as_member: true, has_roles: true })
        expect(fc).toEqual(['overview', 'systems', 'fleets', 'people', 'activity', 'pilots', 'projects', 'you', 'roles'])
    })

    it('adds Roles and Discord to the member tabs of a role holder in the alliance', () => {
        const tabs = campaign_tabs({ kind: 'strategic', features: features as never, has_systems: false, can_manage: false, coordinator_scopes: ['structures'], reads_as_member: true, has_roles: true, can_link_discord: true })
        expect(tabs).toEqual(['overview', 'structures', 'timers', 'fleets', 'people', 'battles', 'roles', 'discord'])
    })

    it('hides Roles from plain members', () => {
        expect(campaign_tabs({ kind: 'strategic', features: features as never, has_systems: false, can_manage: false })).not.toContain('roles')
    })
})

describe('campaign ally view', () => {
    const features = { structures: true, timers: false, fleets: false, theater: false, destruction: false, pilots: false, projects: false }

    it('has no You tab for a pilot who reads the campaign only as an ally', () => {
        expect(campaign_tabs({ kind: 'faction_warfare', features: features as never, has_systems: false, can_manage: false, is_ally: true }))
            .not.toContain('you')
        expect(campaign_tabs({ kind: 'faction_warfare', features: features as never, has_systems: false, can_manage: false }))
            .toContain('you')
    })

    it('has no You tab on a strategic campaign, which has no enlistment', () => {
        expect(campaign_tabs({ kind: 'strategic', features: features as never, has_systems: false, can_manage: false }))
            .not.toContain('you')
    })
})
