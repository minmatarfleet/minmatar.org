import { describe, expect, it } from 'vitest'
import {
    CAMPAIGN_HOST_TYPES,
    campaign_host_value,
    fleet_host_fields,
    fleet_host_groups,
    fleet_types_for_host,
    fleet_visibility,
    host_group_ref,
    parse_campaign_host,
    parse_host_param,
    ping_preview_request,
    schedule_filters,
    tribe_group_path,
} from '@helpers/fleet_hosts'

const DREADS = { id: 1, code: 'dreads', name: 'Dreads', tribe_id: 3, tribe_name: 'Capitals' }
const MINING = { id: 6, code: 'mining', name: 'Mining', tribe_id: 4, tribe_name: 'Supply' }

const ALLIANCE_FLEET = { id: 10, host_group: null, open_to_alliance: false }
const DREADS_FLEET = { id: 11, host_group: DREADS, open_to_alliance: false }
const MINING_OPEN_FLEET = { id: 12, host_group: MINING, open_to_alliance: true }
const FLEETS = [ ALLIANCE_FLEET, DREADS_FLEET, MINING_OPEN_FLEET ]

const form = (values: Record<string, string>) => ({ get: (name: string) => values[name] ?? null })

describe('fleet_visibility', () => {
    it('tags group fleets only: members only unless open', () => {
        expect(fleet_visibility(ALLIANCE_FLEET)).toBeNull()
        expect(fleet_visibility({})).toBeNull()
        expect(fleet_visibility(DREADS_FLEET)).toBe('members_only')
        expect(fleet_visibility(MINING_OPEN_FLEET)).toBe('open')
    })
})

describe('host_group_ref', () => {
    it('keeps only the reference fields and maps a missing host to null', () => {
        expect(host_group_ref({ ...DREADS, extra: 1 } as any)).toEqual(DREADS)
        expect(host_group_ref(null)).toBeNull()
        expect(host_group_ref(undefined)).toBeNull()
    })
})

describe('tribe_group_path', () => {
    it('links the group page, optionally to a tab', () => {
        expect(tribe_group_path(DREADS)).toBe('/alliance/tribes/3/1/')
        expect(tribe_group_path(DREADS, 'fleets')).toBe('/alliance/tribes/3/1/#fleets')
    })
})

describe('fleet_host_groups', () => {
    it('lists each host group once', () => {
        expect(fleet_host_groups([...FLEETS, { id: 13, host_group: DREADS }]).map(g => g.id)).toEqual([1, 6])
    })
})

describe('schedule filters', () => {
    const strategic = { type: 'strategic', host_group: null } as const
    const training = { type: 'training', host_group: null } as const
    const dreads = { type: 'non_strategic', host_group: DREADS } as const
    const mining = { type: 'training', host_group: MINING } as const

    it('has no buttons without fleets, or with one kind of fleet', () => {
        expect(schedule_filters([]).buttons).toEqual([])
        expect(schedule_filters([strategic, strategic]).buttons).toEqual([])
        expect(schedule_filters([dreads, mining]).buttons).toEqual([])
    })

    it('has a button for each kind on the schedule, in a fixed order', () => {
        expect(schedule_filters([dreads, training, strategic]).buttons).toEqual(['strategic', 'training', 'tribe'])
    })

    it('counts a tribe fleet as a tribe fleet, not under its type', () => {
        const { kinds, buttons } = schedule_filters([strategic, mining])
        expect(kinds).toEqual([['strategic'], ['tribe']])
        expect(buttons).toEqual(['strategic', 'tribe'])
    })

    it('shows Your groups only to a pilot in some of the groups, not in none or all', () => {
        const fleets = [strategic, dreads, mining]
        expect(schedule_filters(fleets, []).buttons).toEqual(['strategic', 'tribe'])
        expect(schedule_filters(fleets, [DREADS.id]).buttons).toEqual(['strategic', 'tribe', 'mine'])
        expect(schedule_filters(fleets, [DREADS.id, MINING.id]).buttons).toEqual(['strategic', 'tribe'])
        // With tribe fleets alone, Your groups still narrows the list.
        expect(schedule_filters([dreads, mining], [DREADS.id]).buttons).toEqual(['tribe', 'mine'])
    })

    it('maps the old links to the kinds they showed', () => {
        const fleets = [strategic, training, dreads, mining]
        expect(schedule_filters(fleets, [DREADS.id]).old_links).toEqual({
            alliance: ['strategic', 'training'], tribe: ['tribe'], mine: ['mine'],
        })
        expect(schedule_filters(fleets, [DREADS.id, MINING.id]).old_links.mine).toEqual(['tribe'])
        expect(schedule_filters(fleets, []).old_links.mine).toEqual([])
        expect(schedule_filters([strategic, training]).old_links.alliance).toEqual([])
    })
})

describe('fleet form host fields', () => {
    const groups = [
        { id: 1, allow_open_fleets: false },
        { id: 6, allow_open_fleets: true },
    ]

    it('drops Strategic for group fleets', () => {
        expect(fleet_types_for_host(false)).toEqual(['strategic', 'non_strategic', 'training', 'npsi'])
        expect(fleet_types_for_host(true)).toEqual(['non_strategic', 'training', 'npsi'])
    })

    it('only pre-picks a ?host group the FC can schedule for', () => {
        expect(parse_host_param('6', groups)).toBe(6)
        expect(parse_host_param('7', groups)).toBeNull()
        expect(parse_host_param('x', groups)).toBeNull()
        expect(parse_host_param(null, groups)).toBeNull()
    })

    it('leaves the request as before when the form had no Host row', () => {
        expect(fleet_host_fields(form({ audience_id: '2' }), groups)).toBeNull()
    })

    it('sends no group for the Alliance host', () => {
        expect(fleet_host_fields(form({ host: 'alliance', open_to_alliance: 'on', on_schedule: 'on' }), groups))
            .toEqual({ host_group_id: null, open_to_alliance: false, on_schedule: false })
    })

    it('opens a fleet only for a group that allows it, and schedules only open fleets', () => {
        expect(fleet_host_fields(form({ host: '1', open_to_alliance: 'on', on_schedule: 'on' }), groups))
            .toEqual({ host_group_id: 1, open_to_alliance: false, on_schedule: false })
        expect(fleet_host_fields(form({ host: '6', open_to_alliance: 'on', on_schedule: 'on' }), groups))
            .toEqual({ host_group_id: 6, open_to_alliance: true, on_schedule: true })
        expect(fleet_host_fields(form({ host: '6', open_to_alliance: 'on' }), groups))
            .toEqual({ host_group_id: 6, open_to_alliance: true, on_schedule: false })
        expect(fleet_host_fields(form({ host: '6', on_schedule: 'on' }), groups))
            .toEqual({ host_group_id: 6, open_to_alliance: false, on_schedule: false })
    })

    it('keeps the switches for a group the editor no longer publishes for (the API decides)', () => {
        expect(fleet_host_fields(form({ host: '9', open_to_alliance: 'on', on_schedule: 'on' }), groups))
            .toEqual({ host_group_id: 9, open_to_alliance: true, on_schedule: true })
    })
})

describe('ping_preview_request', () => {
    it('builds an alliance preview from the audience', () => {
        expect(ping_preview_request(form({
            host: 'alliance', fleet_type: 'strategic', description: 'Form up', objective: 'Timer',
            location_id: '60003760', audience_id: '2',
        }))).toEqual({
            type: 'strategic', description: 'Form up', objective: 'Timer',
            doctrine_id: null, doctrine_variant: null, location_id: 60003760, audience_id: 2, host_group_id: null, host_campaign_id: null, campaign_id: null,
            voice_option_id: null, voice_channel_id: null, mumble_open: false,
            open_to_alliance: false,
        })
    })

    it('builds a group preview without an audience and never as Strategic', () => {
        expect(ping_preview_request(form({ host: '1', fleet_type: 'strategic', audience_id: '2' }))).toEqual({
            type: 'non_strategic', description: '', objective: null,
            doctrine_id: null, doctrine_variant: null, location_id: null, audience_id: null, host_group_id: 1, host_campaign_id: null, campaign_id: null,
            voice_option_id: null, voice_channel_id: null, mumble_open: false,
            open_to_alliance: false,
        })
    })

    it('says whether a group fleet is open to the alliance (it reaches corporation channels)', () => {
        expect(ping_preview_request(form({ host: '1', fleet_type: 'mining', open_to_alliance: 'on' })))
            .toMatchObject({ host_group_id: 1, open_to_alliance: true })
        expect(ping_preview_request(form({ host: 'alliance', fleet_type: 'training', open_to_alliance: 'on' })))
            .toMatchObject({ host_group_id: null, open_to_alliance: false })
    })

    it('sends the campaign an alliance fleet counts towards, so its channels are listed', () => {
        expect(ping_preview_request(form({ host: 'alliance', fleet_type: 'strategic', campaign_id: '4' })).campaign_id).toBe(4)
        expect(ping_preview_request(form({ host: 'alliance', fleet_type: 'strategic', campaign_id: '-1' })).campaign_id).toBeNull()
        expect(ping_preview_request(form({ host: '1', fleet_type: 'mining', campaign_id: '4' })).campaign_id).toBe(4)
        expect(ping_preview_request(form({ host: 'campaign:7', campaign_id: '4' })).campaign_id).toBeNull()
    })

    it('treats a form without a Host row as an alliance fleet', () => {
        expect(ping_preview_request(form({ fleet_type: 'training', audience_id: '3' }))).toMatchObject({
            type: 'training', audience_id: 3, host_group_id: null,
        })
    })
})

describe('ping_preview_request voice', () => {
    it('sends the picked voice channel as a string and Mumble access', () => {
        expect(ping_preview_request(form({
            fleet_type: 'training', voice_option_id: '1', voice_channel_id: '1213929683603951696',
        }))).toMatchObject({ voice_option_id: 1, voice_channel_id: '1213929683603951696', mumble_open: false })
        expect(ping_preview_request(form({ fleet_type: 'training', voice_option_id: '2', mumble_open: 'open' })))
            .toMatchObject({ voice_option_id: 2, voice_channel_id: null, mumble_open: true })
    })
})

describe('campaign hosts (docs/campaigns/ally-fleets.md)', () => {
    it('round-trips campaign:<id> and ignores other hosts', () => {
        expect(campaign_host_value(7)).toBe('campaign:7')
        expect(parse_campaign_host('campaign:7')).toBe(7)
        expect(parse_campaign_host('alliance')).toBeNull()
        expect(parse_campaign_host('3')).toBeNull()
        expect(parse_campaign_host('campaign:x')).toBeNull()
        expect(parse_campaign_host(null)).toBeNull()
    })

    it('never offers NPSI to an allied fleet', () => {
        expect(fleet_types_for_host(false, true)).toEqual(CAMPAIGN_HOST_TYPES)
        expect(CAMPAIGN_HOST_TYPES).not.toContain('npsi')
        expect(CAMPAIGN_HOST_TYPES).toContain('strategic')
    })

    it('a campaign host is neither a group nor an audience pick', () => {
        expect(fleet_host_fields(form({ host: 'campaign:7', open_to_alliance: 'on' }), [])).toEqual({
            host_group_id: null,
            open_to_alliance: false,
            on_schedule: false,
        })
        const request = ping_preview_request(form({ host: 'campaign:7', fleet_type: 'npsi', audience_id: '2' }))
        expect(request.host_campaign_id).toBe(7)
        expect(request.host_group_id).toBeNull()
        expect(request.audience_id).toBeNull()
        expect(request.type).toBe('strategic')
    })

    it('alliance and group hosts send no campaign host', () => {
        expect(ping_preview_request(form({ host: 'alliance', fleet_type: 'strategic' })).host_campaign_id).toBeNull()
        expect(ping_preview_request(form({ host: '1', fleet_type: 'training' })).host_campaign_id).toBeNull()
    })
})
