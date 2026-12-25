import { can, legacy_superuser, type GateContext } from '@helpers/gates'
import { t_key, type i18n } from '@helpers/i18n'
import { corporation_settings_sections } from '@helpers/corporations/settings_nav'
import {
    MANAGE_GROUPS,
    MANAGE_SCREENS,
    reachable_manage_screens,
    type ManageGroupKey,
    type ManageScreenKey,
} from '@helpers/manage'
import { TRIBE_GROUP_SECTION_LABELS, tribe_group_settings_nav } from '@helpers/tribe_group_settings'

type Translate = ReturnType<typeof i18n>['t']
type TranslatePath = (path: string) => string

/** What is open on the right of Admin. Nothing on /admin/ itself. */
export interface AdminCurrent {
    screen?:            ManageScreenKey;
    corporation_id?:    number;
    tribe_group_id?:    number;
    /** The open section of a corporation or tribe group. */
    section?:           string;
    /** /admin/corporations/, the list of every corporation. */
    corporations?:      boolean;
    /** /admin/changes/, what everyone changed. */
    changes?:           boolean;
    /** /admin/approve/, what waits for this person, and one request of it. */
    approve?:           boolean;
}

export interface AdminNavEntry {
    id:     string;
    label:  string;
    href:   string;
    active: boolean;
}

export interface AdminNavArea {
    id:         string;
    label:      string;
    /** One of the ten areas' icons; a corporation has its logo instead. */
    icon:       ManageGroupKey | 'changes' | 'approve';
    /** Draws this corporation's logo in place of the icon. */
    corporation_id?: number;
    /** An area that is one screen opens it, instead of a list. */
    href?:      string;
    active:     boolean;
    /** Drawn apart from the areas, with a line between: before them, or after. */
    apart?:     'first' | 'last';
    /** How many wait. */
    count?:     number;
    entries:    AdminNavEntry[];
}

export const admin_corporation_path = (corporation_id: number, section?: string) =>
    `/admin/corporations/${corporation_id}/${section ? `?section=${section}` : ''}`

export const admin_tribe_group_path = (tribe_id: number, group_id: number, section?: string) =>
    `/admin/tribes/${tribe_id}/${group_id}/${section ? `?section=${section}` : ''}`

/** The gear shows for anyone with at least one thing to manage. */
export function can_open_admin(gates: GateContext): boolean {
    if (!gates.user_id) return false
    return legacy_superuser(gates)
        || gates.led_corporations.length > 0
        || gates.led_tribe_groups.length > 0
        || reachable_manage_screens(gates).length > 0
}

/** Superusers can open every corporation's settings, so they get the list of them. */
export const can_list_corporations = (gates: GateContext) => Boolean(gates.user_id) && legacy_superuser(gates)

const pathname_of = (path: string) => path.split(/[?#]/)[0]
const without_slash = (path: string) => path.replace(/\/+$/, '')

/** Whether the page is Admin or one of its screens, so the gear is lit and its section isn't. */
export function on_admin_page(pathname: string, translatePath: TranslatePath): boolean {
    if (pathname.startsWith(translatePath('/admin/'))) return true
    return MANAGE_SCREENS.some((screen) =>
        without_slash(translatePath(pathname_of(screen.path))) === without_slash(pathname)
    )
}

/**
 * Admin's list on the left. Someone who opens any site screen gets the ten
 * areas (only those with something in them), with the corporations and tribe
 * groups they lead under Corporations and Tribes. A CEO or chief with nothing
 * else gets their own corporation and groups in place of the areas, each with
 * its settings sections. Changes comes last for everyone who has a list, and
 * "To approve" first while something waits for them (`waiting`).
 */
export function admin_nav(
    gates: GateContext,
    t: Translate,
    translatePath: TranslatePath,
    current: AdminCurrent = {},
    waiting = 0,
): AdminNavArea[] {
    const areas = settings_nav(gates, t, translatePath, current)
    if (areas.length === 0) return []
    const approve: AdminNavArea[] = waiting > 0 ? [{
        id: 'approve',
        label: t('admin.approve'),
        icon: 'approve',
        href: translatePath('/admin/approve/'),
        active: Boolean(current.approve),
        apart: 'first',
        count: waiting,
        entries: [],
    }] : []
    return [...approve, ...areas, {
        id: 'changes',
        label: t('admin.changes'),
        icon: 'changes',
        href: translatePath('/admin/changes/'),
        active: Boolean(current.changes),
        apart: 'last',
        entries: [],
    }]
}

function settings_nav(
    gates: GateContext,
    t: Translate,
    translatePath: TranslatePath,
    current: AdminCurrent,
): AdminNavArea[] {
    const screens = reachable_manage_screens(gates)

    if (screens.length === 0 && !legacy_superuser(gates))
        return own_nav(gates, t, translatePath, current)

    const corporations: AdminNavEntry[] = [
        ...gates.led_corporations.map(({ corporation_id, name }) => ({
            id: `corporation-${corporation_id}`,
            label: name,
            href: translatePath(admin_corporation_path(corporation_id)),
            active: current.corporation_id === corporation_id,
        })),
    ]
    if (can_list_corporations(gates)) corporations.push({
        id: 'corporations',
        label: t('admin.all_corporations'),
        href: translatePath('/admin/corporations/'),
        active: Boolean(current.corporations) || (
            current.corporation_id !== undefined && !corporations.some((entry) => entry.active)
        ),
    })
    const tribe_groups: AdminNavEntry[] = gates.led_tribe_groups.map((group) => ({
        id: `tribe-group-${group.group_id}`,
        label: group.name,
        href: translatePath(admin_tribe_group_path(group.tribe_id, group.group_id)),
        active: current.tribe_group_id === group.group_id,
    }))
    const on_other_group = current.tribe_group_id !== undefined && !tribe_groups.some((entry) => entry.active)

    return MANAGE_GROUPS.map((area) => {
        const entries: AdminNavEntry[] = [
            ...(area === 'corporations' ? corporations : []),
            ...(area === 'tribes' ? tribe_groups : []),
            ...screens.filter((screen) => screen.group === area).map((screen) => ({
                id: screen.key,
                label: screen.key === 'tribes' ? t('admin.all_tribes') : t(t_key('manage.screen_', screen.key)),
                href: translatePath(screen.path),
                active: current.screen === screen.key || (screen.key === 'tribes' && on_other_group),
            })),
        ]
        const only_tribes = area === 'tribes' && entries.length === 1 && entries[0].id === 'tribes'
        return {
            id: area,
            label: t(t_key('admin.area_', area)),
            icon: area,
            href: only_tribes ? entries[0].href : undefined,
            active: entries.some((entry) => entry.active),
            entries: only_tribes ? [] : entries,
        }
    }).filter((area) => area.href || area.entries.length > 0)
}

function own_nav(
    gates: GateContext,
    t: Translate,
    translatePath: TranslatePath,
    current: AdminCurrent,
): AdminNavArea[] {
    return [
        ...gates.led_corporations.map(({ corporation_id, name }) => {
            const active = current.corporation_id === corporation_id
            return {
                id: `corporation-${corporation_id}`,
                label: name,
                icon: 'corporations' as const,
                corporation_id,
                active,
                entries: corporation_settings_sections().map(({ id, label }) => ({
                    id: `corporation-${corporation_id}-${id}`,
                    label: t(label),
                    href: translatePath(admin_corporation_path(corporation_id, id)),
                    active: active && current.section === id,
                })),
            }
        }),
        ...gates.led_tribe_groups.map(({ group_id, tribe_id, name }) => {
            const active = current.tribe_group_id === group_id
            const sections = tribe_group_settings_nav({
                can_manage: true,
                can_manage_structure: false,
                can_configure: can(gates, 'tribes.configure'),
                can_seat_chiefs: false,
            }).flatMap((group) => group.sections)
            return {
                id: `tribe-group-${group_id}`,
                label: name,
                icon: 'tribes' as const,
                active,
                entries: sections.map((id) => ({
                    id: `tribe-group-${group_id}-${id}`,
                    label: t(TRIBE_GROUP_SECTION_LABELS[id]),
                    href: translatePath(admin_tribe_group_path(tribe_id, group_id, id)),
                    active: active && current.section === id,
                })),
            }
        }),
    ]
}

/** Whether the list on the left already shows a corporation's or group's sections. */
export const has_own_nav = (gates: GateContext) =>
    reachable_manage_screens(gates).length === 0 && !legacy_superuser(gates)
