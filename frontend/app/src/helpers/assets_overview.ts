/** The list on every Assets tab: what the address picks, and how a group and its ships read (docs/idle-assets.md). */
import type { AssetGroup, AssetReason, AssetsCharacter, AssetShip, AssetsOverview, IdleAssets, NeededItems } from '@dtypes/api.minmatar.org'
import { get_assets_overview, get_idle_assets, get_needed_items } from '@helpers/api.minmatar.org/idle_assets'
import { get_corporation_logo, get_player_icon } from '@helpers/eve_image'
import { eve_day_short } from '@helpers/date'
import { counted, fill } from '@helpers/text'

type Translate = (key: any) => string

export const ASSETS_TABS = ['mine', 'corporation', 'alliance'] as const
export type AssetsTab = typeof ASSETS_TABS[number]
export const ASSET_REASONS = ['wrong_place', 'never_used', 'not_used_lately', 'cannot_fly', 'in_safety'] as const satisfies readonly AssetReason[]
export type AssetsGroupBy = 'character' | 'pilot' | 'corporation'

export interface AssetsQuery {
    tab:            AssetsTab;
    reason?:        AssetReason;
    find:           string;
    /** One corporation of the alliance. */
    corporation?:   number;
    /** The other list on Corporation and Alliance: items our orders need. */
    items?:         boolean;
}

/** What each line of a list is. The alliance's are corporations, until a search or one corporation asks for pilots. */
export const grouped_by = ({ tab, find, corporation }: Pick<AssetsQuery, 'tab' | 'find' | 'corporation'>): AssetsGroupBy =>
    tab === 'mine' ? 'character' : tab === 'alliance' && !corporation && !find ? 'corporation' : 'pilot'

export const assets_tab = (value: string | null): AssetsTab => ASSETS_TABS.find((tab) => tab === value) ?? 'mine'

export function read_assets_query(tab: AssetsTab, params: URLSearchParams): AssetsQuery {
    const corporation = tab === 'alliance' ? Number(params.get('corporation')) || undefined : undefined
    return {
        tab,
        reason: ASSET_REASONS.find((reason) => reason === params.get('reason')),
        find: (params.get('find') ?? '').trim().slice(0, 100),
        corporation,
        items: tab !== 'mine' && params.get('view') === 'items',
    }
}

/** The address of a list, without what goes without saying. */
export function assets_params({ reason, find, corporation, items }: AssetsQuery): URLSearchParams {
    const params = new URLSearchParams()
    if (items) params.set('view', 'items')
    if (corporation) params.set('corporation', String(corporation))
    if (reason) params.set('reason', reason)
    if (find) params.set('find', find)
    return params
}

export function assets_path(query: AssetsQuery): string {
    const params = assets_params(query).toString()
    return `/assets/${query.tab === 'mine' ? '' : `${query.tab}/`}${params ? `?${params}` : ''}`
}

/** The list with another reason, or none. The ships to bring on Mine have no search to keep. */
export const reason_path = (query: AssetsQuery, reason?: AssetReason): string =>
    assets_path(query.tab === 'mine' && [reason, query.reason].includes('wrong_place')
        ? { ...query, reason, find: '' }
        : { ...query, reason })

/** The same list for a partial, which needs the tab too. */
export function partial_params(query: AssetsQuery, extra: Record<string, string | number> = {}): string {
    const params = assets_params(query)
    params.set('tab', query.tab)
    for (const [name, value] of Object.entries(extra)) params.set(name, String(value))
    return params.toString()
}

export interface AssetsPageData {
    query:      AssetsQuery;
    overview?:  AssetsOverview;
    /** What somebody waits for, on the pilot's own. */
    mine?:      IdleAssets;
    items?:     NeededItems;
}

export async function load_assets(token: string, query: AssetsQuery): Promise<AssetsPageData> {
    if (query.items && query.tab !== 'mine') return { query, items: await get_needed_items(token, query.tab) }
    const [overview, mine] = await Promise.all([
        get_assets_overview(token, query),
        query.tab === 'mine' ? get_idle_assets(token) : undefined,
    ])
    return { query, overview, mine }
}

export interface AssetPicture {
    src:    string;
    /** A person, not a ship or a logo. */
    face:   boolean;
}

export interface GroupRow {
    key:        number;
    name:       string;
    detail:     string;
    picture?:   AssetPicture;
    /** Leads to another list instead of opening. */
    href?:      string;
}

const face = (character_id: number): AssetPicture => ({ src: get_player_icon(character_id, 64), face: true })

/** `corporations`: how many the list has, to say whose a pilot is.
 * A corporation's row leads to its pilots; the others open into their ships. */
export function group_row(group: AssetGroup, query: AssetsQuery, t: Translate, corporations = 1): GroupRow {
    const { key, name, character_id, corporation_name } = group
    if (grouped_by(query) === 'corporation') return {
        key,
        name: name || t('assets_page.no_corporation'),
        detail: counted(t, 'assets_page.pilots', group.pilots),
        picture: { src: get_corporation_logo(key, 64), face: false },
        href: assets_path({ ...query, corporation: key }),
    }
    const characters = group.characters > 1 ? counted(t, 'assets_page.characters', group.characters) : ''
    const whose = query.tab !== 'mine' && corporations === 1 ? characters : corporation_name || characters
    return { key, name, detail: whose, picture: character_id ? face(character_id) : undefined }
}

export interface ShipReason {
    /** Yellow: why it is idle. Empty when it isn't. */
    reason: string;
    used:   string;
}

/** "Wrong place" with "Last used Mar 4", or "Used Dec 19" for a ship in use. */
export function ship_reason({ reason, last_used }: Pick<AssetShip, 'reason' | 'last_used'>, t: Translate, lang: string): ShipReason {
    const date = last_used ? eve_day_short(lang, last_used) : ''
    if (!reason) return { reason: '', used: date ? fill(t('assets_page.used'), { date }) : '' }
    return {
        reason: t(`assets_page.reason.${reason}`),
        used: date ? fill(t('assets_page.last_used'), { date }) : reason === 'never_used' ? '' : t('assets_page.never_used'),
    }
}

export interface ShipSection {
    character_id:   number;
    name:           string;
    role:           string;
    ships:          AssetShip[];
}

/** One pilot's ships under each of their characters, the main first. */
export function by_character(ships: AssetShip[], t: Translate): ShipSection[] {
    const sections = new Map<number, ShipSection>()
    for (const ship of ships) {
        const section = sections.get(ship.character_id) ?? {
            character_id: ship.character_id,
            name: ship.character_name,
            role: ship.pilot_id ? t(ship.pilot_id === ship.character_id ? 'assets_page.main' : 'assets_page.alt') : '',
            ships: [],
        }
        section.ships.push(ship)
        sections.set(ship.character_id, section)
    }
    return [...sections.values()].sort((a, b) => Number(b.character_id === ships[0].pilot_id) - Number(a.character_id === ships[0].pilot_id))
}

/** Characters the list adds after those with ships: only on the whole list of Mine. */
export const characters_without = (overview: AssetsOverview, { tab, reason, find }: AssetsQuery): AssetsCharacter[] =>
    tab === 'mine' && !reason && !find ? overview.others.filter((character) => !character.has_ships) : []
