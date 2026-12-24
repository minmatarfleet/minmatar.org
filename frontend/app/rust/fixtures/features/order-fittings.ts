/** The Fittings tab of an industry order (#3891). Invented order; hulls as in the SDE. */
import type { OrderFittings, OrderFittingShip } from '@dtypes/api.minmatar.org'

export const claimed_typhoons: OrderFittingShip = {
    item_id: 1, eve_type_id: 644, eve_type_name: 'Typhoon', quantity: 10, fitting_included: true,
    fits: [{ fitting_id: null, name: '[FL33T] Torpedo Typhoon', isk: 82_200_000 }],
}
export const own_maelstroms: OrderFittingShip = {
    item_id: 2, eve_type_id: 24694, eve_type_name: 'Maelstrom', quantity: 120, fitting_included: false,
    fits: [
        { fitting_id: 31, name: '[FL33T] Arty Maelstrom', isk: 48_800_000 },
        { fitting_id: 32, name: '[FL33T] Shield Maelstrom', isk: null },
    ],
}
export const no_fit: OrderFittingShip = { ...own_maelstroms, item_id: 3, eve_type_id: 638, eve_type_name: 'Raven', quantity: 5, fits: [] }

export const builder: OrderFittings = { location_name: 'Huola', ships: [claimed_typhoons], purchase_lists: [] }
export const owner: OrderFittings = { location_name: 'Huola', ships: [own_maelstroms, no_fit], purchase_lists: [] }
export const coming_back: OrderFittings = {
    location_name: 'Huola',
    ships: [own_maelstroms],
    purchase_lists: [
        { id: 71, status: 'pending_fitting', guide_step: 'purchase', ships: [{ eve_type_id: 644, eve_type_name: 'Typhoon', quantity: 80 }] },
        { id: 70, status: 'completed', guide_step: 'contract', ships: [{ eve_type_id: 24694, eve_type_name: 'Maelstrom', quantity: 120 }] },
    ],
}
