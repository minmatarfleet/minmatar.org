import { describe, expect, test } from 'vitest'

import type { Tribe, TribeGroup } from '@dtypes/api.minmatar.org'
import { chief_notice_labels, chief_seat_cards, has_visible_open_seat, help_wanted_props } from '@helpers/tribe_chiefs'

const faye = { character_id: 2120834555, character_name: 'Faye Vaelent' }
const bear = { character_id: 634915984, character_name: 'BearThatCares' }

const tribe = (overrides: Partial<Tribe> = {}): Tribe => ({
    id: 2,
    name: 'Pulse',
    slug: 'pulse',
    description: '',
    content: '',
    image_url: null,
    banner_url: null,
    discord_channel_id: null,
    chief: faye,
    acting_chief: faye,
    chief_is_interim: false,
    can_appoint_chief: false,
    can_set_chief: false,
    can_manage_discord: false,
    has_volunteered: false,
    can_step_down: false,
    discord_channel_text: null,
    discord_guild_text: null,
    is_active: true,
    group_count: 7,
    total_member_count: 40,
    ...overrides,
})

const group = (overrides: Partial<TribeGroup> = {}) => ({
    id: 11,
    tribe_id: 2,
    name: 'Fishermen',
    chief: null,
    acting_chief: faye,
    chief_is_interim: true,
    can_appoint_chief: false,
    has_volunteered: false,
    ...overrides,
}) as TribeGroup

describe('help_wanted_props', () => {
    test('a chiefless group is covered by its tribe chief', () => {
        const props = help_wanted_props(tribe(), group())
        expect(props).toMatchObject({
            tribe_id: 2,
            group_id: 11,
            seat_name: 'Fishermen',
            tribe_name: 'Pulse',
            interim_name: 'Faye Vaelent',
            interim_is_executor: false,
        })
    })

    test('a group in a chiefless tribe is covered by the executor', () => {
        const props = help_wanted_props(
            tribe({ chief: null, acting_chief: bear, chief_is_interim: true }),
            group({ acting_chief: bear, can_appoint_chief: true }),
        )
        expect(props.interim_name).toBe('BearThatCares')
        expect(props.interim_is_executor).toBe(true)
        expect(props.can_appoint).toBe(true)
    })

    test('the tribe seat itself', () => {
        const props = help_wanted_props(
            tribe({ chief: null, acting_chief: bear, chief_is_interim: true, has_volunteered: true }),
        )
        expect(props.group_id).toBeNull()
        expect(props.seat_name).toBe('Pulse')
        expect(props.has_volunteered).toBe(true)
    })
})

const jarek = { character_id: 2130001, character_name: 'Jarek Vollan' }

// Dreads: USTZ seated, EUTZ and AUTZ open.
const seats = (overrides: Partial<TribeGroup> = {}) => group({
    name: 'Dreads',
    chief_is_interim: false,
    chiefs: [
        { region: 'US', label: 'USTZ', chief: jarek, is_open: false, has_volunteered: false, offer_count: 0 },
        { region: 'EU', label: 'EUTZ', chief: null, is_open: true, has_volunteered: false, offer_count: 1 },
        { region: 'AU', label: 'AUTZ', chief: null, is_open: true, has_volunteered: false, offer_count: 0 },
    ],
    ...overrides,
})

describe('chief_seat_cards', () => {
    test('a non-member sees only the seated chiefs', () => {
        const cards = chief_seat_cards(seats())
        expect(cards.map((card) => card.label)).toEqual(['USTZ'])
        expect(cards[0]).toMatchObject({ chief: jarek, action: 'none' })
    })

    test('a member of 30 days gets a Volunteer on each open seat', () => {
        const cards = chief_seat_cards(seats({ is_member: true, can_volunteer_chief: true }))
        expect(cards.map((card) => [card.label, card.action])).toEqual([
            ['USTZ', 'none'], ['EUTZ', 'volunteer'], ['AUTZ', 'volunteer'],
        ])
    })

    test('a newer member sees the seats locked until their date', () => {
        const from = '2027-01-09T10:00:00+00:00'
        const cards = chief_seat_cards(seats({ is_member: true, chief_volunteer_from: from }))
        expect(cards[1]).toMatchObject({ action: 'locked', volunteer_from: from })
    })

    test('a volunteer sees their offer waiting on that seat', () => {
        const group_ = seats({ is_member: true, chief_offer_id: 5 })
        group_.chiefs[1].has_volunteered = true
        const cards = chief_seat_cards(group_)
        expect(cards[1].action).toBe('waiting')
        expect(cards[2].action).toBe('none')
    })

    test('the tribe chief appoints open seats, changes filled ones and sees offers', () => {
        const cards = chief_seat_cards(seats({ can_seat_chief: true }))
        expect(cards.map((card) => card.action)).toEqual(['change', 'appoint', 'appoint'])
        expect(cards[1].offer_count).toBe(1)
    })

    test('a hidden roster leaves out seated chiefs it does not name', () => {
        const group_ = seats({ is_member: true })
        group_.chiefs[0].chief = null
        expect(chief_seat_cards(group_).map((card) => card.label)).toEqual(['EUTZ', 'AUTZ'])
    })
})

describe('chief_notice_labels', () => {
    test('members are told which timezones are open', () => {
        expect(chief_notice_labels(seats({ is_member: true }))).toEqual(['EUTZ', 'AUTZ'])
    })

    test('nobody else sees the notice', () => {
        expect(chief_notice_labels(seats())).toBeNull()
        expect(chief_notice_labels(null)).toBeNull()
    })

    test('no notice once every seat is filled', () => {
        const full = seats({ is_member: true })
        full.chiefs = full.chiefs.map((seat) => ({ ...seat, chief: jarek, is_open: false }))
        expect(chief_notice_labels(full)).toBeNull()
    })

    test('a seat the member already offered for drops out of the notice', () => {
        const offered = seats({ is_member: true })
        offered.chiefs = offered.chiefs.map((seat) => ({ ...seat, has_volunteered: seat.region === 'EU' }))
        expect(chief_notice_labels(offered)).toEqual(['AUTZ'])
    })
})

describe('has_visible_open_seat', () => {
    test('a member or whoever seats chiefs sees an open seat', () => {
        expect(has_visible_open_seat(seats({ is_member: true }))).toBe(true)
        expect(has_visible_open_seat(seats({ can_seat_chief: true }))).toBe(true)
    })

    test('a non-member sees none, so the Fleet Commanders tab leaves the seats off', () => {
        expect(has_visible_open_seat(seats())).toBe(false)
    })

    test('no open seat, or no group, means none', () => {
        const full = seats({ is_member: true })
        full.chiefs = full.chiefs.map((seat) => ({ ...seat, is_open: false }))
        expect(has_visible_open_seat(full)).toBe(false)
        expect(has_visible_open_seat(null)).toBe(false)
    })
})
