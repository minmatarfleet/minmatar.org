/** The one sentence on a doctrine's page that says what the pilot is missing, and the button that fixes it. */
import type { DoctrineReadiness } from '@dtypes/api.minmatar.org'
import type { DoctrineType, FittingItem } from '@dtypes/layout_components'
import { semantic_list } from '@helpers/array'
import { i18n } from '@helpers/i18n'
import { OPS_PATHS } from '@helpers/market_ops_redirect'

type I18n = Pick<ReturnType<typeof i18n>, 'lang' | 't' | 'translatePath'>

export interface DoctrineGapNotice {
    text:       string
    /** The ships pictured beside it, two at most. */
    ship_ids:   number[]
    link?:      { label:string, href:string }
    /** The button opens this fit's skill plan. */
    train?:     { fitting_id:number, fitting_name:string }
}

export const freight_path = (location_id:number) => `/market/freight/calculator/?to=${location_id}`

export const doctrine_fittings = (doctrine:DoctrineType):FittingItem[] => [
    ...doctrine.primary_fittings,
    ...doctrine.support_fittings,
    ...doctrine.utility_fittings,
    ...doctrine.secondary_fittings,
    ...doctrine.capitals_fittings,
    ...(doctrine.alts_fittings ?? []),
]

/** Null when there is nothing to say: the pilot is ready, or the site can't tell. */
export function doctrine_gap_notice(
    doctrine:DoctrineType,
    readiness:DoctrineReadiness | null,
    { lang, t, translatePath }:I18n,
):DoctrineGapNotice | null {
    const gap = readiness?.gap
    if (!gap) return null

    const by_id = new Map(doctrine_fittings(doctrine).map((fitting) => [fitting.id, fitting]))
    const fittings = gap.fitting_ids.flatMap((id) => by_id.get(id) ?? [])
    // Two fits of one hull are one ship.
    const hulls = [...new Map(fittings.map((fitting) => [fitting.ship_id, fitting.ship_name]))]
    if (hulls.length === 0) return null
    const ship_ids = hulls.slice(0, 2).map(([ship_id]) => ship_id)
    const names = hulls.map(([, name]) => name)
    const freight = readiness.to_location_id
        ? { label: t('doctrine.gap.freight'), href: translatePath(freight_path(readiness.to_location_id)) }
        : undefined

    if (gap.kind === 'elsewhere') {
        const ships = semantic_list(lang, names.length > 2
            ? [names[0], t('doctrine.gap.more_ships').replace('{count}', String(names.length - 1))]
            : names)
        const many = names.length > 1
        const text = gap.from_name && readiness.to_name
            ? t(many ? 'doctrine.gap.elsewhere_many' : 'doctrine.gap.elsewhere')
                .replace('{from}', gap.from_name)
                .replace('{to}', readiness.to_name)
            : t(many ? 'doctrine.gap.away_many' : 'doctrine.gap.away')
                .replace('{to}', readiness.to_name
                    ? t('doctrine.gap.to').replace('{place}', readiness.to_name)
                    : t('doctrine.gap.to_unknown'))
        return { text: text.replace('{ships}', ships), ship_ids, link: freight }
    }

    if (gap.kind === 'skills') {
        const days = gap.days ?? 1
        return {
            text: t(days === 1 ? 'doctrine.gap.skills_one' : 'doctrine.gap.skills')
                .replace('{ship}', names[0])
                .replace('{days}', String(days)),
            ship_ids,
            train: { fitting_id: fittings[0].id, fitting_name: fittings[0].fitting_name },
        }
    }

    return {
        text: [
            t(gap.owns_other ? 'doctrine.gap.no_flyable_ship' : 'doctrine.gap.no_ship'),
            t(gap.on_contract ? 'doctrine.gap.on_contract' : 'doctrine.gap.not_on_contract'),
        ].join(' '),
        ship_ids,
        link: gap.on_contract
            ? { label: t('doctrine.gap.contracts'), href: translatePath(OPS_PATHS.contracts) }
            : freight,
    }
}
