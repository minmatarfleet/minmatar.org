import type { FilterSet } from '@dtypes/layout_components'

export const views: FilterSet = {
    label: 'Locations',
    menu_label: 'All locations',
    model: 'view',
    none: 'all',
    counts: 'view_counts',
    options: [
        { value: 'all', label: 'All', count: 17 },
        { value: 'staging', label: 'Staging', count: 2 },
        { value: 'production', label: 'Production', count: 8 },
    ],
}

export const rigs: FilterSet = {
    label: 'Rigs',
    model: 'rigs',
    multiple: true,
    groups: [
        { label: 'Production', drawer_label: 'Production rigs', options: [{ value: 'capital', label: 'Capitals', count: 2 }, { value: 'subcap', label: 'Subcapitals', count: 5 }] },
        { label: 'Science', drawer_label: 'Science rigs', options: [{ value: 'research', label: 'Research', count: 3 }] },
    ],
}

export const order: FilterSet = {
    label: 'Sort by',
    model: 'order',
    options: [{ value: 'new', label: 'Newest' }, { value: 'name', label: 'Name' }],
    picked: 'new',
}
