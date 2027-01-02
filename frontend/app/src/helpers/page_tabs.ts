/**
 * Sibling pages shown as tabs under a PageHeading (#3619). Each group is defined
 * once here, so every page in the group shows the same tabs in the same order.
 */
import { content_tab_path } from '@helpers/content_hub'
import { EXPORTS_PATH } from '@helpers/exports'
import { CONTENT_TABS } from '@helpers/our_content'
import type { MentorsMe } from '@dtypes/api.minmatar.org'
import type { PageHeadingTab } from '@dtypes/layout_components'
import { PRODUCT_TABS, products_path } from '@helpers/products'
import { doctrines_path, type DoctrineTab } from '@helpers/doctrine_board'
import { FLEET_ROLES_PATH, LEARNING_HUB_PATH } from '@/data/guides/urls'
import { MENTORS_PATH, MENTOR_SETTINGS_PATH, has_mentor_settings } from '@helpers/mentors'
import { PRICES_PARAM } from '@helpers/loyalty_prices'

type Translate = (key: any) => string
type TranslatePath = (path: string) => string

/** The Learning Center. Mentors counts the pilots asking this mentor, who also gets the gear: Mentor settings. */
export function learning_tabs(
    t: Translate,
    translatePath: TranslatePath,
    me: Pick<MentorsMe, 'is_mentor' | 'mentor_status' | 'open_asks'> | null = null,
): PageHeadingTab[] {
    return [
        { id: 'guides', label: t('learning.tabs.guides'), href: translatePath(LEARNING_HUB_PATH) },
        { id: 'roles', label: t('learning.tabs.roles'), href: translatePath(FLEET_ROLES_PATH) },
        {
            id: 'mentors',
            label: t('learning.tabs.mentors'),
            href: translatePath(MENTORS_PATH),
            ...(me?.open_asks ? { meta: String(me.open_asks), flag: 'attention' as const } : {}),
        },
        { id: 'skillplans', label: t('learning.tabs.skillplans'), href: translatePath('/learning/skillplans/') },
        ...(has_mentor_settings(me) ? [{ id: 'settings', label: t('mentors.nav.settings'), href: translatePath(MENTOR_SETTINGS_PATH), icon: 'cog' as const }] : []),
    ]
}

export function orders_tabs(t: Translate, translatePath: TranslatePath): PageHeadingTab[] {
    return [
        { id: 'orders', label: t('page_tabs.orders'), href: translatePath('/industry/orders/') },
        { id: 'history', label: t('page_tabs.history'), href: translatePath('/industry/orders/history/') },
    ]
}

/** One order (#3817). Fittings shows for pilots with ships to fit on it (#3891), the gear for managers. */
export function order_tabs(t: Translate, translatePath: TranslatePath, order_id: number, can_manage: boolean, has_fittings = false): PageHeadingTab[] {
    const path = `/industry/orders/${order_id}`
    return [
        { id: 'items', label: t('page_tabs.items'), href: translatePath(`${path}/`) },
        ...(has_fittings ? [{ id: 'fittings', label: t('order_fittings.tab'), href: translatePath(`${path}/fittings/`) }] : []),
        { id: 'coordinators', label: t('industry.orders.coordinators.title'), href: translatePath(`${path}/coordinators/`) },
        { id: 'loyalty_points', label: t('industry.loyalty.page_title'), href: translatePath(`${path}/loyalty-points/`) },
        ...(can_manage ? [{ id: 'settings', label: t('industry.orders.manage.title'), href: translatePath(`${path}/settings/`), icon: 'cog' as const }] : []),
    ]
}

/** The gear is for those who correct timers. */
export function timers_tabs(t: Translate, translatePath: TranslatePath, can_correct = false): PageHeadingTab[] {
    return [
        { id: 'active', label: t('page_tabs.active'), href: translatePath('/universe/timers/') },
        { id: 'history', label: t('page_tabs.history'), href: translatePath('/universe/timers/history/') },
        ...(can_correct ? [{ id: 'manage', label: t('structure_timers_manage.link'), href: translatePath('/universe/timers/manage/'), icon: 'cog' as const }] : []),
    ]
}

export function affiliations_tabs(t: Translate, translatePath: TranslatePath): PageHeadingTab[] {
    return [
        { id: 'groups', label: t('page_tabs.groups'), href: translatePath('/universe/affiliations/') },
        { id: 'agreements', label: t('page_tabs.agreements'), href: translatePath('/universe/affiliations/agreements/') },
    ]
}

/** The Fleets hub. Campaigns shows for pilots with the campaigns.view gate. */
export function fleets_hub_tabs(t: Translate, translatePath: TranslatePath, can_view_campaigns: boolean): PageHeadingTab[] {
    return [
        { id: 'upcoming', label: t('fleets.hub.upcoming'), href: translatePath('/fleets/upcoming/') },
        { id: 'history', label: t('fleets.hub.history'), href: translatePath('/fleets/history/') },
        ...(can_view_campaigns ? [{ id: 'campaigns', label: t('fleets.hub.campaigns'), href: translatePath('/campaigns/') }] : []),
        { id: 'brs', label: t('brs'), href: translatePath('/brs/') },
    ]
}

export function legal_tabs(t: Translate, translatePath: TranslatePath): PageHeadingTab[] {
    return [
        { id: 'privacy', label: t('legal.privacy'), href: translatePath('/legal/privacy/') },
        { id: 'terms', label: t('legal.terms'), href: translatePath('/legal/terms/') },
    ]
}

export function posts_tabs(t: Translate, translatePath: TranslatePath): PageHeadingTab[] {
    return [
        { id: 'posts', label: t('page_tabs.posts'), href: translatePath('/posts/') },
        { id: 'trash', label: t('trash'), href: translatePath('/posts/trash/') },
    ]
}

/** "All posts" is the published propaganda on the content page, which the old "Back to our content" button opened. */
/** Our content: a tab for each kind (#4019). My posts and Trash show them too, with none active. */
export function content_tabs(t: Translate, translatePath: TranslatePath): PageHeadingTab[] {
    return CONTENT_TABS.map((tab) => ({ id: tab, label: t(`our_content.tab.${tab}`), href: translatePath(content_tab_path(tab)) }))
}

export function blueprints_tabs(t: Translate, translatePath: TranslatePath): PageHeadingTab[] {
    return [
        { id: 'originals', label: t('page_tabs.blueprint_originals'), href: translatePath('/industry/blueprints/') },
        { id: 'copies', label: t('page_tabs.blueprint_copies'), href: translatePath('/industry/blueprints/copies/') },
    ]
}

/** Products by what they are: one page filtered by `?tab=`, so pass `active_tab`. */
export function products_tabs(t: Translate, translatePath: TranslatePath): PageHeadingTab[] {
    return PRODUCT_TABS.map((tab) => ({
        id: tab,
        label: t(`industry.products.tab_${tab}`),
        href: translatePath(products_path(tab)),
    }))
}

/** Doctrines by where they are flown from: one page filtered by `?tab=`, so pass `active_tab`. One place needs no tabs. */
export function doctrines_tabs(t: Translate, translatePath: TranslatePath, tabs: DoctrineTab[]): PageHeadingTab[] {
    return tabs.length < 2 ? [] : tabs.map(({ id, place }) => ({
        id,
        label: place.name ?? t(`doctrines.place.${place.kind}`),
        href: translatePath(doctrines_path(id)),
    }))
}

/** Links is only for application staff (`applications.manage`); a corporation's CEO and directors get the rest. */
export function applications_tabs(t: Translate, translatePath: TranslatePath, can_manage = true): PageHeadingTab[] {
    return [
        { id: 'active', label: t('page_tabs.active'), href: translatePath('/alliance/corporations/applications/') },
        { id: 'records', label: t('page_tabs.records'), href: translatePath('/alliance/corporations/applications/records/') },
        ...(can_manage ? [{ id: 'links', label: t('page_tabs.links'), href: translatePath('/alliance/corporations/applications/links/') }] : []),
        { id: 'recruits', label: t('page_tabs.recruits'), href: translatePath('/alliance/corporations/applications/recruits/') },
    ]
}

/** Orders are for alliance and associate members (`market.fitting_buy_orders.create`), Sourcing for any signed-in pilot. */
export function fitting_orders_tabs(t: Translate, translatePath: TranslatePath, can_see_orders: boolean): PageHeadingTab[] {
    return [
        ...(can_see_orders ? [{ id: 'orders', label: t('page_tabs.orders'), href: translatePath('/market/fitting_orders/') }] : []),
        { id: 'sourcing', label: t('page_tabs.sourcing'), href: translatePath('/market/fitting_orders/sourcing/') },
    ]
}

export function ship_orders_tabs(t: Translate, translatePath: TranslatePath): PageHeadingTab[] {
    return [
        { id: 'order', label: t('page_tabs.order'), href: translatePath('/market/ship-orders/') },
        { id: 'yours', label: t('page_tabs.your_orders'), href: translatePath('/market/ship-orders/yours/') },
        { id: 'supply', label: t('page_tabs.supply'), href: translatePath('/market/ship-orders/supply/') },
    ]
}

/** Freight settings is the gear at the end, for freight managers (`freight.manage`) only. */
/** Ships shows for whoever "Who can see Ships" lets in (`freight.ships`), the gear for freight managers. */
export function freight_tabs(t: Translate, translatePath: TranslatePath, can_manage: boolean, can_see_ships = false): PageHeadingTab[] {
    return [
        { id: 'calculator', label: t('page_tabs.calculator'), href: translatePath('/market/freight/calculator/') },
        ...(can_see_ships ? [{ id: 'ships', label: t('page_tabs.ships'), href: translatePath('/market/freight/ships/') }] : []),
        { id: 'contracts', label: t('page_tabs.contracts'), href: translatePath('/market/freight/contracts/') },
        { id: 'history', label: t('page_tabs.history'), href: translatePath('/market/freight/contracts/history/') },
        ...(can_manage ? [{ id: 'settings', label: t('freight.routes.link'), href: translatePath('/market/freight/routes/'), icon: 'cog' as const }] : []),
    ]
}

/** Freight's tabs on the Exports page alone: while it is hidden, no other Freight page has the tab (docs/idle-assets.md). */
export function exports_tabs(t: Translate, translatePath: TranslatePath): PageHeadingTab[] {
    return [...freight_tabs(t, translatePath, false), { id: 'exports', label: t('exports.tab'), href: translatePath(EXPORTS_PATH) }]
}

/** Pilots' ships (docs/idle-assets.md). Hidden for now: no other page links here. The API says who has the last three. */
export function assets_tabs(
    t: Translate,
    translatePath: TranslatePath,
    { corporation = false, alliance = false, settings = false } = {},
): PageHeadingTab[] {
    return [
        { id: 'mine', label: t('assets_page.tab.mine'), href: translatePath('/assets/') },
        ...(corporation ? [{ id: 'corporation', label: t('assets_page.tab.corporation'), href: translatePath('/assets/corporation/') }] : []),
        ...(alliance ? [{ id: 'alliance', label: t('assets_page.tab.alliance'), href: translatePath('/assets/alliance/') }] : []),
        ...(settings ? [{ id: 'settings', label: t('assets_page.tab.settings'), href: translatePath('/assets/settings/'), icon: 'cog' as const }] : []),
    ]
}

/** Buyback settings is the gear at the end, for whoever manages buyback (`buyback.manage`) only. */
export function buyback_tabs(t: Translate, translatePath: TranslatePath, can_manage: boolean): PageHeadingTab[] {
    return [
        { id: 'sell', label: t('page_tabs.sell'), href: translatePath('/market/buyback/') },
        { id: 'buy', label: t('page_tabs.buy'), href: translatePath('/market/buyback/buy/') },
        { id: 'history', label: t('page_tabs.history'), href: translatePath('/market/buyback/history/') },
        ...(can_manage ? [{ id: 'settings', label: t('manage.buyback.crumb'), href: translatePath('/market/buyback/settings/'), icon: 'cog' as const }] : []),
    ]
}

/** Your losses is for whoever can claim, and SRP amounts the gear at the end, for SRP managers (`srp.programs.manage`) only. */
export function srp_tabs(
    t: Translate,
    translatePath: TranslatePath,
    { can_claim = false, can_manage = false } = {},
): PageHeadingTab[] {
    return [
        { id: 'overview', label: t('page_tabs.overview'), href: translatePath('/ships/srp/') },
        ...(can_claim ? [{ id: 'losses', label: t('srp.loss.title'), href: translatePath('/ships/srp/losses/') }] : []),
        { id: 'queue', label: t('ships.srp.queue.page_title'), href: translatePath('/ships/srp/queue/') },
        ...(can_manage ? [{ id: 'amounts', label: t('admin_srp.page_title'), href: translatePath('/ships/srp/programs/'), icon: 'cog' as const }] : []),
    ]
}

/** The LP team also gets the desk, and whoever sets the prices the gear at the end, which opens them over `path`. */
export function loyalty_tabs(
    t: Translate,
    translatePath: TranslatePath,
    path: string,
    { can_manage = false, can_edit_settings = false } = {},
): PageHeadingTab[] {
    return [
        { id: 'sell', label: t('page_tabs.sell_lp'), href: translatePath('/industry/loyalty/') },
        { id: 'buy', label: t('page_tabs.buy_lp'), href: translatePath('/industry/loyalty/buy/') },
        ...(can_manage ? [{ id: 'desk', label: t('page_tabs.lp_desk'), href: translatePath('/industry/loyalty/desk/') }] : []),
        ...(can_edit_settings ? [{ id: 'settings', label: t('industry.loyalty.prices.title'), href: `${path}?${PRICES_PARAM}=1`, icon: 'cog' as const }] : []),
    ]
}

/** Pass a `translatePath` that adds the market and the view, so switching tabs keeps them. */
export function market_seeding_tabs(t: Translate, translatePath: TranslatePath, can_see_contracts: boolean): PageHeadingTab[] {
    return [
        { id: 'items', label: t('seeding.tab.items'), href: translatePath('/market/ops/') },
        ...(can_see_contracts ? [{ id: 'fits', label: t('seeding.tab.fits'), href: translatePath('/market/ops/contracts/') }] : []),
        { id: 'report', label: t('seeding.tab.report'), href: translatePath('/market/ops/report/') },
    ]
}

/** The alliance's member lists. Unregistered pilots are the ones to act on, so their count stands out. */
export function alliance_members_tabs(
    t: Translate,
    translatePath: TranslatePath,
    counts: { members: number; unregistered: number; mains: number },
): PageHeadingTab[] {
    return [
        { id: 'members', label: t('members'), href: translatePath('/alliance/corporations/members/'), meta: String(counts.members) },
        {
            id: 'unregistered',
            label: t('unregistered'),
            href: translatePath('/alliance/corporations/members/unregistered/'),
            meta: String(counts.unregistered),
            ...(counts.unregistered > 0 ? { flag: 'attention' as const } : {}),
        },
        { id: 'mains', label: t('mains'), href: translatePath('/alliance/corporations/members/mains/'), meta: String(counts.mains) },
    ]
}

/** All tribe groups, then one tab per tribe. The gear is the tribes admin page, for `tribes.configure` only. */
export function tribes_tabs(
    t: Translate,
    translatePath: TranslatePath,
    tribes: { slug: string; name: string }[],
    can_configure: boolean,
): PageHeadingTab[] {
    return [
        { id: 'all', label: t('content.filter.all'), href: translatePath('/alliance/tribes/') },
        ...tribes.map(({ slug, name }) => ({
            id: slug,
            label: name,
            href: translatePath(`/alliance/tribes/?tribe=${encodeURIComponent(slug)}`),
        })),
        ...(can_configure ? [{ id: 'admin', label: t('tribes.admin.link'), href: translatePath('/alliance/tribes/admin/'), icon: 'cog' as const }] : []),
    ]
}
