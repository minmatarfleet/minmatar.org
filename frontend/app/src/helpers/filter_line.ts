import type { FilterOption, FilterSet } from '@dtypes/layout_components'

export function filter_options(set: FilterSet): FilterOption[] {
    return [...(set.options ?? []), ...(set.groups ?? []).flatMap(({ options }) => options)]
}

/** Alpine: how many of this set are picked. A set without a `none` is a choice that is always on, so it counts nothing. */
export function picked_count(set: FilterSet): string {
    if (set.multiple) return `${set.model}.length`
    return set.none === undefined ? '0' : `(${set.model} === ${JSON.stringify(set.none)} ? 0 : 1)`
}

/** Alpine: is the set's button filled. */
export function is_picked(set: FilterSet): string {
    if (!set.multiple && set.none === undefined) return 'true'
    return `${picked_count(set)} > 0`
}

export function picked_on_load(set: FilterSet): string[] {
    if (Array.isArray(set.picked)) return set.picked
    return set.picked === undefined || set.picked === set.none ? [] : [set.picked]
}

/** Alpine: undo every set, then tell the list once. */
export function clear_sets(sets: FilterSet[]): string {
    const undone = sets.filter((set) => set.multiple || set.none !== undefined)
    return [
        ...undone.map((set) => `${set.model} = ${set.multiple ? '[]' : JSON.stringify(set.none)}`),
        ...new Set(undone.flatMap(({ change }) => change ?? [])),
    ].join('; ')
}

/** Alpine: the words on a menu's button. A menu of ticks keeps its name; a single choice says what is picked. */
export function button_label(set: FilterSet): string {
    const label = JSON.stringify(set.menu_label ?? set.label)
    if (set.multiple) return label
    const names = JSON.stringify(Object.fromEntries(filter_options(set).filter(({ value }) => value !== set.none).map(({ value, label: name }) => [value, name])))
    return `(${names}[${set.model}] ?? ${label})`
}

/** Alpine: the number on a menu's button, empty when there is none to show. */
export function button_count(set: FilterSet): string {
    if (set.multiple) return `${set.model}.length || ''`
    if (set.counts) return `${set.model} === ${JSON.stringify(set.none ?? null)} ? '' : (${set.counts}[${set.model}] ?? 0)`
    const counts = Object.fromEntries(filter_options(set).filter(({ value, count }) => value !== set.none && count !== undefined).map(({ value, count }) => [value, count]))
    return `(${JSON.stringify(counts)}[${set.model}] ?? '')`
}

/** The same as `is_picked`, for the first paint. */
export function is_picked_on_load(set: FilterSet): boolean {
    return (!set.multiple && set.none === undefined) || picked_on_load(set).length > 0
}
