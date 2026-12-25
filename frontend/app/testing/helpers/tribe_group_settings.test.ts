import { describe, expect, it } from 'vitest'
import type { TribeGroupPublishing } from '@dtypes/api.minmatar.org'
import {
    discord_settings_patch,
    membership_settings_patch,
    ROUNDUP_HOURS,
    parse_settings_section,
    policy_of,
    publishers_of,
    publishing_settings_patch,
    tribe_group_section_partial,
    tribe_group_settings_nav,
} from '@helpers/tribe_group_settings'
import { CONFIG_SECTIONS } from '@helpers/fetching/tribe_group_config_section'

const form = (fields: [string, string][]) => {
    const data = new FormData()
    fields.forEach(([name, value]) => data.append(name, value))
    return data
}

describe('tribe group settings sections', () => {
    it('only knows the settings sections', () => {
        expect(parse_settings_section('discord')).toBe('discord')
        expect(parse_settings_section('publishing')).toBe('publishing')
        expect(parse_settings_section('requirements')).toBe('requirements')
        expect(parse_settings_section('ranks')).toBe('ranks')
        expect(parse_settings_section('external_guild')).toBe('external_guild')
        expect(parse_settings_section('about')).toBe('about')
        expect(parse_settings_section('log')).toBe('log')
        expect(parse_settings_section('chiefs')).toBe('chiefs')
        expect(parse_settings_section('members')).toBeNull()
        expect(parse_settings_section(null)).toBeNull()
    })

    it('knows every configuration section, so none of their panels gets a 400', () => {
        for (const name of CONFIG_SECTIONS) expect(parse_settings_section(name)).toBe(name)
    })
})

describe('Discord settings patch', () => {
    it('sends the channel id as a string', () => {
        expect(discord_settings_patch(form([['discord_channel_id', '1172908092573360149']]))).toEqual({
            discord_channel_id: '1172908092573360149',
        })
    })

    it('sends the freight switches only from the freight form', () => {
        expect(discord_settings_patch(form([
            ['discord_channel_id', ''],
            ['freight_posts', 'on'],
            ['freight_contract_alerts', 'on'],
        ]))).toEqual({
            discord_channel_id: null,
            freight_contract_alerts: true,
            freight_daily_summary: false,
        })
        expect(discord_settings_patch(form([['freight_contract_alerts', 'on']]))).not.toHaveProperty('freight_contract_alerts')
    })

    it('clears back to the tribe channel when empty', () => {
        expect(discord_settings_patch(form([['discord_channel_id', '']]))).toEqual({ discord_channel_id: null })
    })

    it('leaves the channel alone when the form has no picker', () => {
        expect(discord_settings_patch(form([]))).toEqual({})
    })
})

describe('Publishing settings patch', () => {
    it('sends policies and chosen pilots', () => {
        expect(publishing_settings_patch(form([
            ['post_policy', 'chosen'],
            ['post_publishers', '9001'],
            ['post_publishers', '9002'],
            ['post_publishers', '9001'],
            ['fleet_policy', 'members'],
            ['fleet_publishers', '9003'],
            ['event_policy', 'chiefs'],
        ]))).toEqual({
            track_mining_by_default: false,
            post_policy: 'chosen',
            post_publisher_character_ids: [9001, 9002],
            fleet_policy: 'members',
            event_policy: 'chiefs',
        })
    })

    it('never sends the superuser switches', () => {
        const patch = publishing_settings_patch(form([['post_policy', 'chiefs']]))
        expect(patch).not.toHaveProperty('fleets_enabled')
        expect(patch).not.toHaveProperty('events_enabled')
        expect(patch).not.toHaveProperty('allow_open_fleets')
        expect(patch).not.toHaveProperty('allow_alliance_posts')
        expect(patch.track_mining_by_default).toBe(false)
    })

    it('sends an empty list when every chosen pilot was removed', () => {
        expect(publishing_settings_patch(form([['event_policy', 'chosen']])).event_publisher_character_ids).toEqual([])
    })

    it('treats an unknown policy as chiefs only', () => {
        expect(publishing_settings_patch(form([['post_policy', 'everyone']])).post_policy).toBe('chiefs')
    })
})

describe('Publishing settings readers', () => {
    const settings = {
        group_id: 1,
        post_policy: 'chosen',
        fleet_policy: 'chiefs',
        event_policy: 'members',
        post_publishers: [{ character_id: 1, character_name: 'Guth' }],
        fleet_publishers: [],
        event_publishers: [],
    } as unknown as TribeGroupPublishing

    it('reads a kind\'s policy and publishers', () => {
        expect(policy_of(settings, 'post')).toBe('chosen')
        expect(policy_of(settings, 'event')).toBe('members')
        expect(publishers_of(settings, 'post')).toEqual([{ character_id: 1, character_name: 'Guth' }])
    })
})

describe('discord_settings_patch: daily roundup', () => {
    it('sends the roundup switch and hour when the form has them', () => {
        expect(discord_settings_patch(form([
            ['discord_channel_id', ''],
            ['roundup_enabled', 'on'],
            ['roundup_hour', '18'],
        ]))).toEqual({ discord_channel_id: null, roundup_enabled: true, roundup_hour: 18 })
    })

    it('turns the roundup off when the switch is not sent', () => {
        expect(discord_settings_patch(form([['roundup_hour', '20']]))).toMatchObject({
            roundup_enabled: false,
            roundup_hour: 20,
        })
    })

    it('leaves the hour out when it is not 0-23', () => {
        for (const hour of ['24', '-1', 'x', '']) {
            const patch = discord_settings_patch(form([['roundup_enabled', 'on'], ['roundup_hour', hour]]))
            expect(patch.roundup_enabled).toBe(true)
            expect(patch).not.toHaveProperty('roundup_hour')
        }
    })

    it('lists the 24 EVE hours', () => {
        expect(ROUNDUP_HOURS).toHaveLength(24)
        expect(ROUNDUP_HOURS[0]).toEqual({ value: 0, label: '00:00' })
        expect(ROUNDUP_HOURS[20]).toEqual({ value: 20, label: '20:00' })
    })
})

describe('membership settings', () => {
    it('trims the note to new members and caps it at 1000 characters', () => {
        expect(membership_settings_patch(form([['welcome_note', '  Glad to have you.  ']]))).toEqual({ welcome_note: 'Glad to have you.' })
        expect(membership_settings_patch(form([['welcome_note', 'x'.repeat(1200)]])).welcome_note).toHaveLength(1000)
        expect(membership_settings_patch(form([]))).toEqual({ welcome_note: '' })
    })
})

describe('Settings tab section list', () => {
    const none = { can_manage: false, can_manage_structure: false, can_configure: false, can_seat_chiefs: false }
    const ids = (access: Partial<typeof none>) => tribe_group_settings_nav({ ...none, ...access })
        .map((group) => `${group.id}: ${group.sections.join(' ')}`)

    it('gives a chief the profile, Discord and members sections, in order', () => {
        expect(ids({ can_manage: true })).toEqual([
            'profile: about chiefs requirements ranks',
            'discord: discord external_guild fleet_pings',
            'members: membership publishing',
        ])
    })

    it('adds the Superuser sections only for tribes.configure', () => {
        expect(ids({ can_manage: true, can_configure: true }).at(-1)).toBe('superuser: rules grants locks log')
        expect(ids({ can_manage: true }).some((group) => group.startsWith('superuser'))).toBe(false)
    })

    it('gives the People Team chiefs, ranks and the second server without leading', () => {
        expect(ids({ can_manage_structure: true })).toEqual([
            'profile: chiefs ranks',
            'discord: external_guild',
        ])
    })

    it('gives whoever only seats chiefs just the Chiefs section', () => {
        expect(ids({ can_seat_chiefs: true })).toEqual(['profile: chiefs'])
    })

    it('leaves out every group with nothing in it', () => {
        expect(ids({})).toEqual([])
    })
})

describe('tribe_group_section_partial', () => {
    const group = { tribe_id: 3, id: 12, name: 'Capitals / Carriers' }

    it('loads a section of the settings partial', () => {
        expect(tribe_group_section_partial('ranks', group)).toBe('/partials/tribe_group_settings_component/?section=ranks&tribe_id=3&group_id=12')
    })

    it('loads fleet pings from their own partial, with the group\'s name encoded', () => {
        expect(tribe_group_section_partial('fleet_pings', group)).toBe('/partials/tribe_group_corporation_follows_component/?tribe_id=3&group_id=12&group_name=Capitals+%2F+Carriers')
    })
})
