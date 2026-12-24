// The cards of the landing pages, as pilots see them. Counts are Amamake's, December 2026.
import { i18n } from '@helpers/i18n'
import { industry_cards, market_cards, ships_cards } from '@helpers/landing_cards'

const { t, translatePath } = i18n(new URL('https://my.minmatar.org/market/'))

export const market_landing = market_cards(t, translatePath, { location_id: 1022167642188, location_name: 'Amamake', items: 17, ships: 6 })
export const market_landing_with_ship_orders = market_cards(t, translatePath, { location_id: 1022167642188, location_name: 'Amamake', items: 17, ships: 6 }, true)
export const industry_landing = industry_cards(t, translatePath)
export const ships_landing = ships_cards(t, translatePath, true)
export const ships_landing_without_srp = ships_cards(t, translatePath, false)
