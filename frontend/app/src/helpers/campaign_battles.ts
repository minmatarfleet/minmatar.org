/** Shared by the campaign battle card and the Battles table. */
import type { CampaignBattle } from '@dtypes/api.minmatar.org'

type Translate = (key: any) => string

/** Where a battle's name links: its report, else zKillboard's related page. */
export function battle_href(battle: CampaignBattle): string {
    return battle.report_url || battle.zkillboard_url || ''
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
        case 'failed': return t('campaigns.battles.status_failed')
        default: return ''
    }
}
