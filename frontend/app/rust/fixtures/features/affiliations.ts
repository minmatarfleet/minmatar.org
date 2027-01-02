import type { IntelPromises, IntelFliesWith, IntelRecommendation, IntelKnownStructure, IntelRecord, IntelStandingGroup, IntelStandingGroupPage, IntelStandingAgreement, IntelStandings } from '@dtypes/api.minmatar.org'

// Every group, pilot, place and agreement here is invented.

export const promises = (fields: Partial<IntelPromises> = {}): IntelPromises => ({ no_shooting: [], regions: [], no_warmongering: false, ...fields })

const group = (id: number, name: string, standing: IntelStandingGroup['standing'], stagings: string[] = [], structures = 0): IntelStandingGroup => ({
    kind: 'alliance', id, name, standing, talking_about: '', we_promised: promises(), stagings, structures, alliances: [], alliance_count: 0, logo_id: null,
})

const side = (id: number, name: string, standing: 'friend' | 'enemy') => ({ kind: 'alliance' as const, id, name, standing, logo_id: null })

const enemies = ['Glass Lantern', 'Copper Wake', 'Salt Wardens', 'Hollow Bell', 'Gravel Pact', 'Night Ferry', 'Tin Harvest', 'Broad Arrow',
    'Wet Slate', 'Low Lantern', 'Amber Drift', 'Cold Harbour', 'Long Furrow', 'Pale Anvil', 'Rust Choir', 'Stone Ledger',
    'Blunt Harrow', 'Ember Toll', 'Second Tide', 'Far Kiln', 'Grey Mile']

export const standings: IntelStandings = {
    can_edit: true,
    campaign: null,
    groups: [
        { ...group(101, 'Harbor Lights', 'friend', ['Amamake']), we_promised: promises({ no_shooting: ['everything'], no_warmongering: true }) },
        { ...group(102, 'Paper Wolves', 'frenemy'), we_promised: promises({ no_shooting: ['xl_structures', 'l_structures', 'm_structures', 'drills'], regions: [{ id: 1, name: 'Northlight' }] }) },
        { ...group(103, 'Quiet Orbit', 'developing', ['Tama']), talking_about: 'docking in Huola' },
        ...enemies.map((name, index) => group(110 + index, name, 'enemy', index === 0 ? ['Huola', 'Lamaa'] : [], index === 0 ? 72 : 0)),
        group(140, 'Paper Kite', null, ['Kamela']),
    ],
}

const ally = (id: number, name: string) => ({ kind: 'alliance' as const, id, name, logo_id: null })

/** In the order they joined: the first one's logo is the coalition's. */
const allied = ['Hearthguard Federation', 'Tallow Street Team', 'Young Masons Benevolent Association', 'Lime Kiln', 'Gull Point', 'Saddlers', 'Sons of Birch', 'Granite Rising', 'Slate Society']
    .map((name, index) => ally(160 + index, name))
const league = { kind: 'coalition' as const, id: 9, name: 'The Birch League', logo_id: 160 }

export const standings_with_a_coalition: IntelStandings = {
    ...standings,
    groups: [
        { ...group(9, league.name, 'frenemy'), ...league, we_promised: promises({ regions: [{ id: 4, name: 'Duskreach' }, { id: 3, name: 'Highfell' }] }), alliances: allied.slice(0, 5), alliance_count: allied.length },
        group(110, 'Glass Lantern', 'enemy'),
    ],
}

export const first_day: IntelStandings = {
    can_edit: true,
    groups: [],
    campaign: { id: 4, name: 'Example Campaign', groups: [side(101, 'Harbor Lights', 'friend'), side(110, 'Glass Lantern', 'enemy')] },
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
    we_promised: null,
    they_promised: null,
    blue: false,
    until: null,
    ended_on: null,
    agreed_with: '',
    about: '',
    groups: [],
    character_id: null,
    character_name: '',
    role: '',
    discord_name: '',
    discord_id: null,
    our_character_id: null,
    our_character_name: '',
    writer_id: 201,
    writer_name: 'Wick Tender',
    can_change: true,
    created_at: '2026-12-20T18:00:00Z',
    updated_at: '2026-12-21T18:00:00Z',
    ...fields,
})

const flies = (id: number, name: string, relation: string, likely: boolean, share: number): IntelFliesWith => ({
    kind: 'alliance', id, name, relation, likely, affiliation_id: id, share, since: '2026-10-01',
})

const structure = (type_id: number, type_name: string, system_name: string, fields: Partial<IntelKnownStructure> = {}): IntelKnownStructure => ({
    record_id: null, type_id, type_name, system_name, place: '', state: '', timer: null, last_seen: '2026-12-22T10:00:00Z', audience: 'alliance', owner: '', ...fields,
})

const kill = (killmail_id: number, at: string, type_id: number, type_name: string, place = ''): IntelRecommendation['proof'][number] => ({
    at, type_id, type_name, place, killmail_id, other_kind: 'alliance', other_id: 116, other_name: 'Tin Harvest',
})

const likely = (key: string, reason: IntelRecommendation['reason'], system_name: string, fields: Partial<IntelRecommendation>): IntelRecommendation => ({
    key, reason, system_name, kind: 'structure', type_id: null, type_name: '', places: [], count: 1, pilots: 0, days: 0, name: '', who: '', proof: [], ...fields,
})

const drill = { type_id: 81826, type_name: 'Metenox Moon Drill' }
const recommendations: IntelRecommendation[] = [
    likely('drill:1', 'drill_lost', 'Kourmonen', { ...drill, places: ['VII, moon 4'], proof: [kill(2, '2026-11-28T10:00:00Z', 81826, drill.type_name), kill(1, '2026-10-03T10:00:00Z', 81826, drill.type_name)] }),
    likely('offices:1', 'offices_destroyed', 'Lamaa', {
        type_id: 2233, type_name: 'Customs Office', places: ['I', 'III'], count: 2,
        proof: [kill(4, '2026-12-09T11:00:00Z', 2233, 'Customs Office', 'I'), kill(3, '2026-12-09T10:00:00Z', 2233, 'Customs Office', 'III')],
    }),
    likely('staging:1', 'deaths', 'Kamela', { kind: 'staging', places: ['Their Fortizar'], pilots: 19, days: 14, proof: [kill(5, '2026-12-20T10:00:00Z', 587, 'Rifter')] }),
    likely('cache:1', 'new_ship', 'Huola', { kind: 'ship_cache', pilots: 16, days: 9 }),
    likely('timer:1', 'timer_owner', 'Lamaa', { type_id: 35833, type_name: 'Fortizar', places: ['Wax Works'], proof: [{ ...kill(0, '2026-12-14T10:00:00Z', 35833, 'Fortizar'), killmail_id: null }] }),
    likely('scan:1', 'scan', 'Kamela', { type_id: 35832, type_name: 'Astrahus', places: ['Glass Lantern forward base'], name: 'Glass Lantern forward base', who: 'Tovi Karsk', proof: [{ ...kill(0, '2026-12-12T10:00:00Z', 35832, 'Astrahus'), killmail_id: null }] }),
    likely('skyhook:1', 'skyhook_lost', 'Kourmonen', { type_id: 81080, type_name: 'Orbital Skyhook', places: ['III'], proof: [kill(6, '2026-12-02T10:00:00Z', 81080, 'Orbital Skyhook')] }),
    likely('timer:2', 'timer_defended', 'Kamela', { type_id: 35832, type_name: 'Astrahus', pilots: 12, proof: [{ ...kill(0, '2026-11-14T10:00:00Z', 35832, 'Astrahus'), killmail_id: null }] }),
    likely('bridge:1', 'holds', 'Lamaa', { type_id: 35841, type_name: 'Ansiblex Jump Gate' }),
]

export const enemy: IntelStandingGroupPage = {
    kind: 'alliance',
    id: 110,
    name: 'Glass Lantern',
    standing: 'enemy',
    talking_about: '',
    logo_id: null,
    coalition: null,
    alliances: [],
    can_edit: true,
    adds: ['structure', 'staging', 'ship_cache', 'agreement', 'contact', 'note'],
    saves_for: ['alliance', 'fleet_commanders', 'diplomats'],
    saves_agreements_for: ['alliance', 'members', 'leaders', 'strategic'],
    reading: false,
    main_alliance: '',
    blue_warning: null,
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
    fights_in: { days: 30, systems: [{ system_id: 30003067, name: 'Huola', kills: 1142 }, { system_id: 30003068, name: 'Kourmonen', kills: 88 }, { system_id: 30003063, name: 'Lamaa', kills: 1 }] },
    recommendations: {
        ready: true,
        items: recommendations,
        decided: [{ ...likely('drill:2', 'drill_lost', 'Lamaa', { ...drill, places: ['V, moon 1'] }), id: 7, verdict: 'confirmed' }],
    },
}

export const enemy_for_a_pilot: IntelStandingGroupPage = {
    ...enemy,
    can_edit: false,
    adds: [],
    saves_for: [],
    saves_agreements_for: [],
    recommendations: null,
    records: enemy.records.filter((row) => row.audience === 'alliance').map((row) => ({ ...row, can_change: false })),
}

/** Nobody saved where they stage: Recon is asked to. */
export const enemy_for_recon: IntelStandingGroupPage = {
    ...enemy,
    can_edit: false,
    adds: ['structure', 'staging', 'ship_cache', 'note'],
    saves_for: ['alliance', 'fleet_commanders'],
    saves_agreements_for: [],
    records: enemy.records.filter((row) => row.kind === 'note').map((row) => ({ ...row, can_change: row.id === 5 })),
}

const harbor = ally(101, 'Harbor Lights')

export const friend: IntelStandingGroupPage = {
    ...enemy,
    id: 101,
    name: 'Harbor Lights',
    standing: 'friend',
    blue_warning: { state: 'not_blue', ended_on: null, alliances: [] },
    fights_in: null,
    recommendations: { ready: true, items: [], decided: [] },
    structures: [],
    flies_with: [],
    records: [
        record(11, 'agreement', {
            we_promised: promises({ no_shooting: ['xl_structures', 'l_structures', 'm_structures', 'drills', 'pocos'], regions: [{ id: 1, name: 'Northlight' }], no_warmongering: true }),
            they_promised: promises({ no_shooting: ['l_structures', 'drills'], regions: [{ id: 2, name: 'Eastmark' }, { id: 3, name: 'Highfell' }] }),
            blue: true, agreed_with: 'Edda Tarn', until: '2026-12-27', audience: 'members', groups: [harbor],
        }),
        record(12, 'agreement', {
            we_promised: promises({ no_shooting: ['miners'] }), they_promised: promises({ no_shooting: ['miners'] }),
            text: 'Until the ice runs out.', audience: 'strategic', groups: [harbor, { kind: 'alliance', id: 102, name: 'Paper Wolves', logo_id: 102 }],
        }),
        record(13, 'agreement', { we_promised: promises(), they_promised: promises({ no_warmongering: true }), ended_on: '2026-11-30', groups: [harbor] }),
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
    fights_in: null,
    recommendations: { ready: false, items: [], decided: [] },
    records: [],
    structures: [],
    flies_with: [],
}

/** Nothing but a full pact, for a pilot: it takes Overview's place. */
export const pact_only: IntelStandingGroupPage = {
    ...friend,
    can_edit: false,
    adds: [],
    blue_warning: null,
    recommendations: null,
    records: [
        record(14, 'agreement', { we_promised: promises({ no_shooting: ['everything'], no_warmongering: true }), they_promised: promises({ no_shooting: ['everything'], no_warmongering: true }), blue: true, groups: [harbor], can_change: false }),
    ],
}

const league_pact = (can_change: boolean) => record(40, 'agreement', {
    we_promised: promises({ regions: [{ id: 4, name: 'Duskreach' }, { id: 3, name: 'Highfell' }] }),
    they_promised: promises({ no_shooting: ['drills', 'miners'] }),
    agreed_with: 'Kael Ordane', audience: 'members', about: league.name, groups: [league], can_change,
})

export const coalition: IntelStandingGroupPage = {
    ...enemy,
    ...league,
    standing: 'frenemy',
    alliances: allied,
    recommendations: null,
    flies_with: [],
    blue_warning: { state: 'not_blue', ended_on: null, alliances: ['Tallow Street Team', 'Lime Kiln'] },
    fights_in: { days: 5, systems: [{ system_id: 30003067, name: 'Huola', kills: 440 }, { system_id: 30003063, name: 'Lamaa', kills: 290 }] },
    records: [
        league_pact(true),
        record(41, 'staging', { system_id: 30003067, system_name: 'Huola', purpose: 'main', about: 'Lime Kiln' }),
        record(42, 'note', { text: 'They vote on everything.', about: league.name }),
    ],
    structures: [structure(35833, 'Fortizar', 'Huola', { owner: 'Lime Kiln' }), structure(35832, 'Astrahus', 'Lamaa', { owner: 'Gull Point' })],
}

export const alliance_in_a_coalition: IntelStandingGroupPage = {
    ...enemy,
    id: 161,
    name: 'Tallow Street Team',
    standing: 'frenemy',
    coalition: league,
    records: [league_pact(true)],
    structures: [],
    fights_in: null,
}

const agreement = (id: number, fields: Partial<IntelStandingAgreement>): IntelStandingAgreement => ({
    id, groups: [harbor], we_promised: promises(), they_promised: promises(), until: null, audience: 'alliance', ...fields,
})

export const agreements: IntelStandingAgreement[] = [
    agreement(1, { we_promised: promises({ no_shooting: ['xl_structures', 'l_structures', 'm_structures', 'drills'] }), they_promised: promises({ no_shooting: ['m_structures'] }), until: '2028-03-14' }),
    agreement(2, { groups: [ally(104, 'Tideline-Prime')], we_promised: promises({ regions: [{ id: 2, name: 'Eastmark' }] }), they_promised: promises({ regions: [{ id: 2, name: 'Eastmark' }] }), until: '2028-04-02' }),
    agreement(3, { groups: [ally(105, 'Lowland.'), ally(106, 'Overtide.')], we_promised: promises({ no_shooting: ['pocos'] }), until: '2028-05-20', audience: 'leaders' }),
    agreement(4, { groups: [league], we_promised: promises({ no_shooting: ['xl_structures', 'l_structures'] }), they_promised: promises({ no_warmongering: true }), audience: 'members' }),
]

export const coalition_options = {
    flies_with: 'Hearthguard Federation',
    offered: [{ id: 161, name: 'Tallow Street Team', share: 0.76 }, { id: 162, name: 'Young Masons Benevolent Association', share: 0.74 }, { id: 163, name: 'Lime Kiln', share: null }],
    agreements: ['Hearthguard Federation'],
}
