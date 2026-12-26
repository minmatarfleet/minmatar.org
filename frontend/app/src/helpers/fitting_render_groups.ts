/**
 * A fitting's slots as the `Fit` block shows them: high, mid, low, rigs,
 * subsystems, service slots, drones, cargo and the pods, each as one group, with repeated
 * modules counted once. Used by the fitting page and the FittingView.
 */
import type { CargoItem, FittingGroup, FittingGroupKey, Module } from '@dtypes/layout_components'
import type { Fitting } from '@dtypes/api.minmatar.org'
import type { i18n } from '@helpers/i18n'
import { parse_eft_for_render, parse_pod } from '@helpers/fit_parser.ts'

type Translate = ReturnType<typeof i18n>['t']

/** Repeated modules as one line with an amount; offline ones apart from online ones. */
export function as_cargohold(input: Module[]): CargoItem[] {
    const output: CargoItem[] = []
    input.forEach((item) => {
        if (item === null) return
        const existing = output.find((i) => i.name === item.name && Boolean(i.offline) === Boolean(item.offline))
        if (existing && existing.amount) existing.amount++
        else output.push({ id: item.id, name: item.name, amount: 1, ...(item.offline && { offline: true }) })
    })
    return output
}

export async function fitting_render_groups(fitting: Pick<Fitting, 'eft_format' | 'minimum_pod' | 'recommended_pod'>, t: Translate): Promise<FittingGroup[]> {
    const parsed = await parse_eft_for_render(fitting.eft_format ?? '')
    const groups: FittingGroup[] = []
    const slot = (key: FittingGroupKey, name: string, modules: Module[] | undefined) => {
        if ((modules?.length ?? 0) > 0) groups.push({ key, name, modules: as_cargohold(modules ?? []) })
    }
    slot('high', t('high_power'), parsed?.high_slots)
    slot('mid', t('medium_power'), parsed?.med_slots)
    slot('low', t('low_power'), parsed?.low_slots)
    slot('rigs', t('rig_slot'), parsed?.rig_slots)
    slot('subsystems', t('subsystems'), parsed?.subsystem_slots)
    slot('services', t('service_slots'), parsed?.service_slots)
    if ((parsed?.drones?.length ?? 0) > 0) groups.push({ key: 'drones', name: t('drones'), modules: parsed?.drones ?? [] })
    if ((parsed?.cargohold?.length ?? 0) > 0) groups.push({ key: 'cargo', name: t('cargo_hold'), modules: parsed?.cargohold ?? [] })

    const minimum_pod: CargoItem[] = fitting.minimum_pod ? await parse_pod(fitting.minimum_pod) : []
    const recommended_pod: CargoItem[] = fitting.minimum_pod ? await parse_pod(fitting.recommended_pod) : []
    if (minimum_pod.length > 0) groups.push({ key: 'minimum_pod', name: t('minimum_pod'), modules: minimum_pod })
    if (recommended_pod.length > 0) groups.push({ key: 'recommended_pod', name: t('recommended_pod'), modules: recommended_pod })
    return groups
}
