/** Shared by the campaign battle card and the Battles table. */
import type { CampaignBattle } from '@dtypes/api.minmatar.org'
import { escape_html } from '@helpers/string'

type Translate = (key: any) => string

/** Where a battle's name links: its report, else br.evetools' related page. */
export function battle_href(battle: CampaignBattle): string {
    return battle.report_url || battle.brtools_url || ''
}

/** A battle over several systems links br.evetools once per system; one system keeps the single link. */
export function brtools_system_links(battle: CampaignBattle): CampaignBattle['brtools_links'] {
    return (battle.brtools_links ?? []).length > 1 ? battle.brtools_links : []
}

/** "+2 systems" for a battle over several systems, else "". */
export function more_systems_text(battle: CampaignBattle, t: Translate): string {
    const count = battle.other_system_names.length
    if (count === 0) return ''
    return (count === 1 ? t('campaigns.battles.more_system') : t('campaigns.battles.more_systems'))
        .replace('~COUNT', String(count))
}

export interface BattleSystemRow {
    key:            string;
    /** The battle's first row carries its report link, status and Remove. */
    first:          boolean;
    system_name:    string;
    started_at:     string | null;
    isk_destroyed:  number;
    allies:         CampaignBattle['allies'];
    brtools_url:    string;
}

/**
 * The Battles table's rows: one per system of each battle, in the order the
 * fighting reached them, so each row has a single br.evetools link. A battle
 * the API sends without systems (an older backend, or a report still waiting
 * for its kills) stays one row from its totals.
 */
export function battle_system_rows(battle: CampaignBattle, t: Translate): BattleSystemRow[] {
    const systems = battle.systems ?? []
    if (systems.length === 0) {
        return [{
            key: `${battle.id}`,
            first: true,
            system_name: battle.solar_system_name || t('campaigns.battles.report'),
            started_at: battle.started_at,
            isk_destroyed: battle.isk_destroyed,
            allies: battle.allies,
            brtools_url: battle.brtools_url,
        }]
    }
    return systems.map((system, index) => ({
        key: `${battle.id}-${system.solar_system_id}`,
        first: index === 0,
        system_name: system.solar_system_name,
        started_at: system.started_at,
        isk_destroyed: system.isk_destroyed,
        allies: system.allies,
        brtools_url: system.brtools_url,
    }))
}

/** What an added report still waits for, or "" once it counts. */
export function battle_report_status_text(battle: CampaignBattle, t: Translate): string {
    if (battle.source !== 'report') return ''
    switch (battle.report_status) {
        case 'pending': return t('campaigns.battles.status_pending')
        case 'needs_link': return t('campaigns.battles.status_needs_link')
        case 'unavailable': return t('campaigns.battles.status_unavailable')
        case 'failed': return t('campaigns.battles.status_failed')
        default: return ''
    }
}

/**
 * The Alpine call that asks before taking a report off, then posts
 * `op=remove_report` to the Battles partial and swaps it back. The dialog
 * renders `content` as HTML, so the system name is escaped.
 */
export function remove_report_dialog_call(battle: CampaignBattle, t: Translate, partial_url: string, target: string): string {
    const name = battle.solar_system_name || t('campaigns.battles.report')
    const url = `${partial_url}&op=remove_report&battle_id=${battle.id}`
    return `show_confirm_dialog(${JSON.stringify({
        title: t('campaigns.battles.remove_title').replace('~NAME', name),
        content: `<p>${escape_html(t('campaigns.battles.remove_confirm'))}</p>`,
        hx: { method: 'post', url, target, swap: 'outerHTML' },
    })})`
}
