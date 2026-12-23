import type { SrpMyTotals, SrpRole } from '@dtypes/api.minmatar.org'

const M = 1_000_000

export const support_role: SrpRole = {
    role: 'fleet-support',
    covered_percent: 90,
    ships: [
        { type_id: 17740, name: 'Vindicator', amount: 1625 * M, covered_percent: 90 },
        { type_id: 29986, name: 'Legion', amount: 700 * M, covered_percent: 80 },
        { type_id: 22442, name: 'Eos', amount: 550 * M, covered_percent: 95 },
        { type_id: 22474, name: 'Damnation', amount: 475 * M, covered_percent: 90 },
        { type_id: 12017, name: 'Devoter', amount: 425 * M, covered_percent: 100 },
        { type_id: 22468, name: 'Claymore', amount: 325 * M, covered_percent: null },
    ],
    recent: { approved: 8000 * M, rejected: 0 },
    all_time: { approved: 25_500 * M, rejected: 1000 * M },
}

export const damage_role: SrpRole = {
    role: 'damage',
    covered_percent: 50,
    ships: [
        { type_id: 17726, name: 'Apocalypse Navy Issue', amount: 450 * M, covered_percent: 55 },
        { type_id: 24694, name: 'Maelstrom', amount: 100 * M, covered_percent: 45 },
    ],
    recent: { approved: 12_000 * M, rejected: 1000 * M },
    all_time: { approved: 30_000 * M, rejected: 3000 * M },
}

/** Nothing claimed, and no value known for the ship yet. */
export const cyno_role: SrpRole = {
    role: 'cynos',
    covered_percent: null,
    ships: [{ type_id: 11963, name: 'Rapier', amount: 200 * M, covered_percent: null }],
    recent: { approved: 0, rejected: 0 },
    all_time: { approved: 600 * M, rejected: 0 },
}

export const my_totals: SrpMyTotals = {
    recent: { paid: 1200 * M, approved: 4, rejected: 1, average_paid: 1500 * M, more_than_percent: 60 },
    all_time: { paid: 4750 * M, approved: 12, rejected: 1, average_paid: 2000 * M, more_than_percent: 85 },
}

export const no_claims: SrpMyTotals = {
    recent: { paid: 0, approved: 0, rejected: 0, average_paid: 1500 * M, more_than_percent: null },
    all_time: { paid: 0, approved: 0, rejected: 0, average_paid: 2000 * M, more_than_percent: null },
}

/** Too few pilots claimed to say what the average is. */
export const no_average: SrpMyTotals = {
    recent: { paid: 300 * M, approved: 1, rejected: 0, average_paid: null, more_than_percent: null },
    all_time: { paid: 300 * M, approved: 1, rejected: 0, average_paid: null, more_than_percent: null },
}
