// Fixtures for the Sourcing tab. Made-up pilots, prices and orders; real items.
import type { SourcingManage, SourcingMine, SourcingNeed, SourcingPosted, SourcingRecommended, SourcingState } from '@dtypes/api.minmatar.org'

const DUE = '2027-01-06T15:00:00Z'
const MEMBRANE = { type_id: 18819, name: 'Centum A-Type Kinetic Energized Membrane' }
const HARDENER = { type_id: 15705, name: 'Republic Fleet EM Armor Hardener' }
const REINFORCER = { type_id: 31021, name: 'Large Thermal Armor Reinforcer I' }

const recommend = (item: typeof MEMBRANE, spiked: number, substituted: number, used: number, quantity: number, pay: number, save: number): SourcingRecommended =>
    ({ ...item, used, spiked, substituted, quantity, pay, save, jita_buy: Math.round(pay * 0.94), jita_sell: Math.round(pay * 1.06), usual: Math.round(pay * 1.2) })
export const recommended = [
    recommend(MEMBRANE, 3, 1, 7, 30, 38_600_000, 185_000_000),
    recommend(HARDENER, 0, 5, 6, 15, 19_800_000, 136_000_000),
    recommend(REINFORCER, 5, 0, 12, 120, 6_694_500, 45_700_000),
]

const claimant = (character_id: number, character_name: string, quantity: number, delivered: number, started = true) =>
    ({ character_id, character_name, quantity, delivered, started, start_by: '2026-12-27T15:00:00Z', due_at: DUE })
export const posted: SourcingPosted[] = [
    { ...MEMBRANE, item_id: 1, wanted: 30, claimed: 30, delivered: 10, due_at: DUE, claims: [claimant(2112625428, 'Kaelen Voss', 15, 10), claimant(2112625429, 'Dessa Vorn', 10, 0), claimant(2112625430, 'Rilka Oske', 5, 0, false)] },
    { ...HARDENER, item_id: 2, wanted: 15, claimed: 0, delivered: 0, due_at: DUE, claims: [] },
]

export const manage: SourcingManage = { posted: [], recommended, room_isk: 5_000_000_000, deliver_days: 14, can_post: true }

const need = (item_id: number, item: typeof MEMBRANE, quantity: number, wanted: number, pay: number): SourcingNeed =>
    ({ ...item, item_id, quantity, wanted, pay, jita_buy: Math.round(pay * 0.94), isk_needed: Math.round(pay * 0.955), make: Math.round(pay * 0.045), start_by: '2026-12-27T15:00:00Z', due_at: DUE })
export const needed = [need(1, MEMBRANE, 30, 30, 38_600_000), need(2, HARDENER, 15, 15, 19_800_000), need(3, REINFORCER, 60, 120, 6_694_500)]

const claim = (claim_id: number, item: typeof MEMBRANE, stage: string, more: Partial<SourcingMine> = {}): SourcingMine => ({
    ...item, claim_id, stage, quantity: 60, unit_price: 6_694_500, problem: '', start_by: '2026-12-27T15:00:00Z', due_at: DUE,
    closed_at: null, delivered: 0, jita_buy: 6_314_000, stay_under: 6_595_566, contract_to: 'Mirre Tash', can_give_back: true, ...more,
})
export const waiting = claim(1, REINFORCER, 'waiting')
export const buying = claim(2, REINFORCER, 'buying')
export const part_delivered = claim(3, REINFORCER, 'buying', { delivered: 20 })
export const wrong_price = claim(4, REINFORCER, 'buying', { problem: 'price' })
export const contract_up = claim(5, MEMBRANE, 'contract_up', { quantity: 10, delivered: 10, unit_price: 50_100_000, can_give_back: false })
export const paid = claim(6, HARDENER, 'done', { quantity: 10, delivered: 10, unit_price: 21_000_000, closed_at: '2026-12-21T12:00:00Z', can_give_back: false })
export const not_started = claim(7, MEMBRANE, 'not_started', { closed_at: '2026-12-22T12:00:00Z', can_give_back: false })

export const pilot: SourcingState = {
    has_access: true, room_isk: 1_000_000_000,
    contract_from: 'Jita IV - Moon 4 - Caldari Navy Assembly Plant',
    needed, mine: [], manage: null,
}
