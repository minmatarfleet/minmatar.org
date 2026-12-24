import type { IntelFliesWith, IntelKnownStructure, IntelRecord, IntelStandingGroup, IntelStandingGroupPage, IntelStandings } from '@dtypes/api.minmatar.org'

// Every group, pilot and place here is invented.

const group = (id: number, name: string, standing: IntelStandingGroup['standing'], stagings: string[] = [], structures = 0): IntelStandingGroup => ({
    kind: 'alliance', id, name, standing, stagings, structures,
})

const enemies = ['Glass Lantern', 'Copper Wake', 'Salt Wardens', 'Hollow Bell', 'Gravel Pact', 'Night Ferry', 'Tin Harvest', 'Grey Mile']

export const standings: IntelStandings = {
    can_edit: true,
    campaign: null,
    groups: [
        group(101, 'Harbor Lights', 'friend', ['Amamake']),
        group(102, 'Paper Wolves', 'frenemy'),
        ...enemies.map((name, index) => group(110 + index, name, 'enemy', index === 0 ? ['Huola', 'Lamaa'] : [], index === 0 ? 72 : 0)),
    ],
}

export const first_day: IntelStandings = {
    can_edit: true,
    groups: [],
    campaign: { id: 4, name: 'Example Campaign', groups: [group(101, 'Harbor Lights', 'friend'), group(110, 'Glass Lantern', 'enemy')] },
}

export const nobody_yet: IntelStandings = { can_edit: false, campaign: null, groups: [] }

const record = (id: number, kind: IntelRecord['kind'], fields: Partial<IntelRecord>): IntelRecord => ({
    id,
    kind,
    audience: 'alliance',
    system_id: null,
    system_name: '',
    place: '',
    type_id: null,
    purpose: '',
    ships: [],
    text: '',
    character_id: null,
    character_name: '',
    role: '',
    discord_name: '',
    discord_id: null,
    our_character_id: null,
    our_character_name: '',
    writer_id: 201,
    writer_name: 'Wick Tender',
    created_at: '2026-12-20T18:00:00Z',
    updated_at: '2026-12-21T18:00:00Z',
    ...fields,
})

const flies = (id: number, name: string, relation: string, likely: boolean, share: number): IntelFliesWith => ({
    kind: 'alliance', id, name, relation, likely, affiliation_id: id, share, since: '2026-10-01',
})

const structure = (type_id: number, type_name: string, system_name: string, fields: Partial<IntelKnownStructure> = {}): IntelKnownStructure => ({
    record_id: null, type_id, type_name, system_name, place: '', state: '', timer: null, last_seen: '2026-12-22T10:00:00Z', audience: 'alliance', ...fields,
})

export const enemy: IntelStandingGroupPage = {
    kind: 'alliance',
    id: 110,
    name: 'Glass Lantern',
    standing: 'enemy',
    can_edit: true,
    reading: false,
    main_alliance: '',
    records: [
        record(1, 'staging', { system_id: 30003067, system_name: 'Huola', place: 'Their Fortizar', purpose: 'main', audience: 'fleet_commanders' }),
        record(2, 'staging', { system_id: 30003063, system_name: 'Lamaa', purpose: 'capitals' }),
        record(3, 'ship_cache', { system_id: 30003063, system_name: 'Lamaa', ships: [{ type_id: 24692, name: 'Abaddon', count: 40 }, { type_id: 22474, name: 'Damnation', count: 12 }], audience: 'fleet_commanders' }),
        record(4, 'note', { text: 'They will not take a fight without their dreads.' }),
        record(5, 'note', { text: 'Their Fortizar runs low on fuel at the end of each month.', audience: 'fleet_commanders' }),
        record(6, 'structure', { type_id: 2233, system_id: 30003063, system_name: 'Lamaa', place: 'II' }),
    ],
    structures: [
        structure(35834, 'Keepstar', 'Lamaa', { place: 'Lamaa - Long Room' }),
        structure(35833, 'Fortizar', 'Huola', { state: 'armor', timer: '2026-12-26T18:45:00Z' }),
        structure(2233, 'Customs Office', 'Lamaa', { record_id: 6, place: 'II' }),
    ],
    flies_with: [flies(120, 'Little Lantern', 'pet', true, 0.58), flies(121, 'Salt Wardens', 'ally', false, 0.34)],
}

export const enemy_for_a_pilot: IntelStandingGroupPage = {
    ...enemy,
    can_edit: false,
    records: enemy.records.filter((row) => row.audience === 'alliance'),
}

export const friend: IntelStandingGroupPage = {
    ...enemy,
    id: 101,
    name: 'Harbor Lights',
    standing: 'friend',
    structures: [],
    flies_with: [],
    records: [
        record(7, 'contact', { character_id: 202, character_name: 'Edda Tarn', role: 'Their diplomat', our_character_name: 'Wick Tender', discord_name: 'eddatarn', discord_id: '1', audience: 'diplomats' }),
        record(8, 'staging', { system_id: 30002537, system_name: 'Amamake', purpose: 'main' }),
    ],
}

export const unread: IntelStandingGroupPage = {
    ...enemy,
    id: 130,
    name: 'Broken Compass',
    standing: null,
    reading: true,
    records: [],
    structures: [],
    flies_with: [],
}
