/** The cards on the Market, Ships, Industry, Alliance and Tools landing pages (#3762). */
import type { LandingCardData } from '@dtypes/layout_components'
import type { RestockCount } from '@dtypes/api.minmatar.org'
import { BUILD_PLANNER_PATH } from '@helpers/build_profit'
import { counted, fill } from '@helpers/text'

type Translate = (key: any) => string
type TranslatePath = (path: string) => string

/** The Market seeding line: what Amamake is short of, or a fixed line when the count can't be loaded. */
export function restock_line(t: Translate, count: RestockCount | null): string {
    if (!count)
        return t('landing.market_ops.line')

    const { items, ships, location_name } = count
    if (!items && !ships)
        return fill(t('landing.market_ops.stocked'), { market: location_name })

    const parts = [
        items ? counted(t, 'landing.market_ops.items', items) : null,
        ships ? counted(t, 'landing.market_ops.ships', ships) : null,
    ].filter((part) => part !== null)

    return fill(t('landing.market_ops.restock'), { what: parts.join(` ${t('landing.market_ops.and')} `) })
}

export const market_cards = (t: Translate, path: TranslatePath, restock: RestockCount | null, can_order_ships = false): LandingCardData[] => [
    { title: t('buyback.page_title'), line: t('landing.buyback.line'), href: path('/market/buyback/'), picture: '/images/buyback-card.webp', brightness: 0.85 },
    { title: t('freight'), line: t('landing.freight.line'), href: path('/market/freight/calculator/'), picture: '/images/freight-tile-background.webp', brightness: 0.55 },
    { title: t('industry.loyalty.page_title'), line: t('landing.loyalty.line'), href: path('/industry/loyalty/'), picture: '/images/loyalty-points-cover.webp', brightness: 0.35 },
    { title: t('staging_supply.ops.page_title'), line: restock_line(t, restock), href: path('/market/ops/'), picture: '/images/sellorders-tile-background.webp', brightness: 0.85 },
    { title: t('fitting_buy.page_title'), line: t('landing.fitting_orders.line'), href: path('/market/fitting_orders/'), picture: '/images/fittings-tile-background.webp', brightness: 0.75 },
    ...(can_order_ships ? [
        { title: t('ship_orders.title'), line: t('landing.ship_orders.line'), href: path('/market/ship-orders/'), picture: '/images/doctrines-tile-background.webp', brightness: 0.65 },
    ] : []),
]

export const ships_cards = (t: Translate, path: TranslatePath, can_view_srp: boolean): LandingCardData[] => [
    { title: t('fittings'), line: t('landing.fittings.line'), href: path('/ships/fittings/'), picture: '/images/fittings-tile-background.webp', brightness: 0.75 },
    { title: t('doctrines.page_title'), line: t('landing.doctrines.line'), href: path('/ships/doctrines/'), picture: '/images/doctrines-tile-background.webp', brightness: 0.65 },
    ...(can_view_srp ? [
        { title: t('ships.srp.page_title'), line: t('landing.srp.line'), href: path('/ships/srp/'), picture: '/images/srp-tile-background.webp', brightness: 0.45 },
    ] : []),
]

export const industry_cards = (t: Translate, path: TranslatePath): LandingCardData[] => [
    { title: t('landing.planner.title'), line: t('landing.planner.line'), href: path(BUILD_PLANNER_PATH), picture: '/images/subcapital-production-cover.webp', brightness: 0.75 },
    { title: t('industry.products.page_title'), line: t('landing.products.line'), href: path('/industry/products/'), picture: '/images/products-tile-background.webp', brightness: 0.35 },
    { title: t('industry.orders.page_title'), line: t('landing.orders.line'), href: path('/industry/orders/'), picture: '/images/orders-tile-background.webp', brightness: 0.45 },
    { title: t('industry.blueprints.page_title'), line: t('landing.blueprints.line'), href: path('/industry/blueprints/'), picture: '/images/blueprint-card.webp', brightness: 0.85 },
]

export const alliance_cards = (t: Translate, path: TranslatePath): LandingCardData[] => [
    { title: t('landing.tribes.title'), line: t('landing.tribes.line'), href: path('/alliance/tribes/'), picture: '/images/sigs-tile-background.webp', brightness: 0.45 },
    { title: t('corporations.page_title'), line: t('landing.corporations.line'), href: path('/alliance/corporations/'), picture: '/images/corporations-tile-background.webp', brightness: 0.85 },
    { title: t('content.page_title'), line: t('landing.content.line'), href: path('/alliance/content/'), picture: '/images/propaganda-card.webp', brightness: 0.5 },
    { title: t('alliance.values.page_title'), line: t('landing.values.line'), href: path('/alliance/values/'), picture: '/images/teams-tile-background.jpg', brightness: 0.9 },
    { title: t('alliance.story.page_title'), line: t('landing.story.line'), href: path('/alliance/story/'), picture: '/images/alliance-card.webp', brightness: 0.9 },
]

/** A card shows only to who can open its page. */
export const tools_cards = (
    t: Translate,
    path: TranslatePath,
    { can_view_timers = false, can_view_moons = false, can_view_capitals = false, can_view_affiliations = false } = {},
): LandingCardData[] => [
    ...(can_view_timers ? [
        { title: t('structure_timers'), line: t('landing.timers.line'), href: path('/intel/timers/active/'), picture: '/images/timers-tile-background.webp', brightness: 0.75 },
    ] : []),
    ...(can_view_moons ? [
        { title: t('intel.moon_tracking.page_title'), line: t('landing.moons.line'), href: path('/intel/moons/'), picture: '/images/moon-tracking-tile-background.webp', brightness: 0.65 },
    ] : []),
    ...(can_view_capitals ? [
        { title: t('capital_intel.page_title'), line: t('landing.capitals.line'), href: path('/intel/capitals/'), picture: '/images/capital-production-cover.webp', brightness: 0.65 },
    ] : []),
    ...(can_view_affiliations ? [
        { title: t('intel.affiliations.page_title'), line: t('landing.affiliations.line'), href: path('/intel/affiliations/'), picture: '/images/sigs-tile-background.webp', brightness: 0.45 },
    ] : []),
    { title: t('intel.combatlog.page_title'), line: t('landing.combatlog.line'), href: path('/intel/combatlog/'), picture: '/images/combatlog-tile-background.webp', brightness: 0.65 },
    { title: t('fitting_buy.page_title'), line: t('landing.fitting_orders.line'), href: path('/market/fitting_orders/'), picture: '/images/fittings-tile-background.webp', brightness: 0.75 },
]
