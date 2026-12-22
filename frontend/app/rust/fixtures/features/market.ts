// Fixtures for the market blocks. Amounts are Amamake's, December 2026.
import type { RestockContracts, RestockItem, RestockItems } from '@dtypes/api.minmatar.org'

const item = (type_id: number, item_name: string, facts: Partial<RestockItem> = {}): RestockItem => ({
    type_id,
    item_name,
    item_type: 'low_slot',
    bring: 0,
    slow_week: 0,
    busy_week: 0,
    sold_7d: 0,
    listed: 0,
    days_left: null,
    times_jita: null,
    sells_for: 0,
    used_on: ['AC Wolf'],
    ...facts,
})

const damage_control = item(2048, 'Damage Control II', { bring: 742, slow_week: 742, busy_week: 1714, sold_7d: 742, listed: 670, days_left: 6, times_jita: 1.3, sells_for: 356_160_000, used_on: ['AC Wolf', 'Pointrunner Vexor', 'Pulse Retribution', 'Tackle Slasher'] })
const cap_booster = item(41490, 'Navy Cap Booster 3200', { item_type: 'consumable', bring: 297, slow_week: 961, busy_week: 5302, sold_7d: 3159, listed: 1625, days_left: 3, times_jita: 1.2, sells_for: 282_150_000, used_on: ['Archon'] })
const coating = item(2281, 'Multispectrum Coating II', { bring: 5, slow_week: 5, busy_week: 5, sold_7d: 5, days_left: 0, sells_for: 1_150_000 })
const sensor_booster = item(1952, 'Sensor Booster II', { item_type: 'medium_slot', slow_week: 85, busy_week: 448, sold_7d: 85, listed: 900, days_left: 74, times_jita: 1.2 })

const amamake = { location_id: 1022167642188, location_name: 'Amamake' }

export const restock_low: RestockItems = {
    ...amamake,
    synced_at: '2026-12-22T03:00:00Z',
    items: [damage_control, cap_booster, coating],
}

export const restock_every_item: RestockItems = { ...restock_low, items: [...restock_low.items, sensor_booster] }

export const restock_fits: RestockContracts = {
    ...amamake,
    fits: [
        { fitting_id: 501, fitting_name: 'Pointrunner Vexor', ship_id: 626, sold_30d: 22 },
        { fitting_id: 502, fitting_name: 'AC Wolf', ship_id: 11371, sold_30d: 12 },
        { fitting_id: 503, fitting_name: 'Bhaalgorn', ship_id: 17920, sold_30d: 0 },
    ],
}

export const restock_fits_unsold: RestockContracts = {
    ...restock_fits,
    fits: restock_fits.fits.filter((fit) => fit.sold_30d === 0),
}
