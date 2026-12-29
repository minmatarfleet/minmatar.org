import { can, type GateContext } from '@helpers/gates'
import { on_admin_page } from '@helpers/admin'
import { corporation_path } from '@helpers/corporations/detail'

export type NeocomSectionKey =
    'alliance' | 'corporation' | 'fleets' | 'ships' | 'learning' | 'market' | 'industry' | 'universe'

export interface NeocomSection {
    key:         NeocomSectionKey;
    /** i18n keys, shown as a name in the phone menu and as a tooltip in the sidebar. */
    title:       string;
    description: string;
    href:        string;
    active:      boolean;
}

/**
 * The addresses each section holds besides pages under its own name. Every page
 * of the site belongs to one, except the home page, the account, tasks, Admin
 * (which have their own buttons), the assistants page and the legal pages.
 */
const ALSO_ALLIANCE = ['/brand', '/posts', '/media', '/creators', '/surveys', '/newsletter', '/warzone', '/amamake-market']
const ALSO_FLEETS = ['/campaigns', '/brs', '/voice']
const ALSO_UNIVERSE = ['/structures', '/intel', '/dscan', '/celestials']

/**
 * The site's sections, in menu order, as this pilot sees them. The desktop
 * sidebar (Neocom) and the phone menu (PhoneMenu) both list exactly these.
 */
export function get_neocom_sections(
    gates: GateContext,
    page: string,
    translatePath: (path: string) => string,
): NeocomSection[] {
    // Admin's screens keep their addresses, but only the gear is lit on them.
    const on_admin = on_admin_page(page, translatePath)
    const on = (...paths: string[]) => !on_admin && paths.some((path) => page.startsWith(translatePath(path)))

    // CEOs and directors get a shortcut to their corporation's page (the first
    // one they're CEO of), lit on any corporation page they lead.
    const led_corporation_paths = gates.led_corporations.map((corporation) =>
        corporation_path(corporation.corporation_id, corporation.name)
    )
    const led_corporation_path = led_corporation_paths[0]
    const on_led_corporation = on(...led_corporation_paths)

    const section = (key: NeocomSectionKey, description: string, path: string, active: boolean): NeocomSection =>
        ({ key, title: `neocom.${key}`, description, href: translatePath(path), active })

    return [
        section('alliance', 'alliance.description', '/alliance/', on('/alliance', ...ALSO_ALLIANCE) && !on_led_corporation),
        ...(led_corporation_path ? [
            section('corporation', 'neocom.corporation_description', led_corporation_path, on_led_corporation),
        ] : []),
        ...(can(gates, 'fleets.view') ? [section('fleets', 'fleets.description', '/fleets/upcoming/', on('/fleets', ...ALSO_FLEETS))] : []),
        section('ships', 'ships.description', '/ships/', on('/ships', '/assets')),
        section('learning', 'learning.description', '/learning/', on('/learning', '/guides')),
        section('market', 'market.description', '/market/', on('/market', '/industry/loyalty')),
        section('industry', 'industry.description', '/industry/', on('/industry') && !on('/industry/loyalty')),
        section('universe', 'universe.description', '/universe/', on('/universe', ...ALSO_UNIVERSE)),
    ]
}

/**
 * The section the path at the top starts with: the one the menu lights. A
 * corporation's page stays under Alliance, where the list of corporations is.
 */
export function lit_section(sections: NeocomSection[]): NeocomSection | undefined {
    const lit = sections.find((section) => section.active)
    return lit?.key === 'corporation' ? sections.find((section) => section.key === 'alliance') : lit
}
