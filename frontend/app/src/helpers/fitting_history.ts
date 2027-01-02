import type { FittingChange, FittingChangeSwap } from '@dtypes/api.minmatar.org'
import type { useTranslations } from '@i18n/utils'

type Translate = ReturnType<typeof useTranslations>

/** Two kinds of module are named when together they are no longer than this. */
const TWO_NAMES = 38

/** What a row says: the kinds of module, or else refits, cargo, the name or the description. */
export function fitting_change_summary(change:FittingChange, t:Translate):string {
    const { groups, refits, cargo, new_name } = change
    if (groups.length > 0) {
        const pair = groups.slice(0, 2).join(', ')
        const named = pair.length <= TWO_NAMES ? pair : groups[0]
        const more = groups.length - (named === pair ? Math.min(groups.length, 2) : 1)
        return more > 0 ? `${named} +${more}` : named
    }
    if (refits.length === 1) return t('fitting_history.one_refit')
    if (refits.length > 1) return t('fitting_history.refits').replace('{count}', String(refits.length))
    if (cargo.length > 0) return t('fitting_history.cargo')
    return new_name ? t('fitting_history.name') : t('fitting_history.description')
}

/** The type whose picture a row has: the first module or cargo item that changed, or null for the ship. */
export function fitting_change_picture({ modules, refits, cargo }:FittingChange):number | null {
    const swap = modules[0] ?? (refits.length === 0 ? cargo[0] : undefined)
    return swap?.new?.type_id ?? swap?.old?.type_id ?? null
}

export interface FittingSwapText {
    old:        string
    old_id:     number | null
    /** The old one as a phone says it, under the new one. */
    was:        string
    new:        string
    new_id:     number | null
    /** Nothing took its place. */
    removed:    boolean
    /** How many changed; 1 when each side says its own. */
    count:      number
}

export function fitting_swap_text(swap:FittingChangeSwap, lang:string, t:Translate):FittingSwapText {
    const { old: before, new: after, in_slot } = swap
    // A stack that grew, shrank or was replaced by another number of something says both.
    const uneven = before !== null && after !== null && before.count !== after.count
    const label = (item:FittingChangeSwap['old']) =>
        item && (uneven ? `${item.name} ×${item.count.toLocaleString(lang)}` : item.name)
    const old_label = label(before)
    const nothing = t(in_slot ? 'fitting_history.empty_slot' : 'fitting_history.nothing')
    return {
        old: old_label ?? nothing,
        old_id: before?.type_id ?? null,
        was: old_label ? t('fitting_history.was').replace('{item}', () => old_label) : t(in_slot ? 'fitting_history.was_empty_slot' : 'fitting_history.was_nothing'),
        new: label(after) ?? nothing,
        new_id: after?.type_id ?? null,
        removed: after === null,
        count: uneven ? 1 : (after ?? before)?.count ?? 1,
    }
}
