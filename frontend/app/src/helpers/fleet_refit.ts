import type { FleetCompositionEntry } from '@helpers/api.minmatar.org/fleets'
import { parse_eft } from '@helpers/eft'
import type { TranslationKey } from '@helpers/i18n'

/** Build a custom refit from the slot-swap form: swap_<index>=<cargo module>. */
export const refit_from_swaps = (target:FleetCompositionEntry, data:FormData, t:(key:TranslationKey) => string) => {
    const parsed = parse_eft(target.eft_format)
    const swaps:{ out:string; in:string }[] = []
    for (const module of parsed.modules) {
        const swap_in = ((data.get(`swap_${module.index}`) as string | null) ?? '').trim()
        if (swap_in) swaps.push({ out: module.name, in: swap_in })
    }
    if (swaps.length === 0) throw new Error(t('refit_no_swaps'), { cause: 400 })

    // A spare module can only fill as many slots as the cargohold carries.
    const stock = Object.fromEntries(parsed.cargo.map(item => [ item.name, item.quantity ]))
    const used:Record<string, number> = {}
    for (const swap of swaps) {
        used[swap.in] = (used[swap.in] ?? 0) + 1
        if (used[swap.in] > (stock[swap.in] ?? 0))
            throw new Error(t('refit_not_enough_in_cargo').replace('{module}', swap.in).replace('{count}', String(stock[swap.in] ?? 0)), { cause: 400 })
    }

    // The backend derives name/cargo/notes from the swaps, builds the refit
    // EFT and saves it in-game under the FC.
    const typed_name = ((data.get('name') as string | null) ?? '').trim()
    return {
        name: typed_name || null,
        swaps: swaps.map(swap => ({ module_out: swap.out, module_in: swap.in })),
    }
}
