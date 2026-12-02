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
