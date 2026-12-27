// Rows of the buyback settings lists, as the page's partial builds them.
const remove = (name: string, vals: Record<string, number>) =>
    ({ label: 'Remove', name: `Remove: ${name}`, vals: { action: 'remove', ...vals } })
const station = (name: string, location_id: number) => ({
    name,
    actions: [
        { label: 'Make main', name: `Make main: ${name}`, vals: { action: 'main', location_id } },
        remove(name, { location_id }),
    ],
})

export const stations = [
    { name: 'Amo - Minmatar Ore Reprocessing', tag: 'Main', actions: [] },
    station('Auner VIII - Moon 10 - Thukker Mix Factory', 60014131),
    station('Gukarla - Hydra Freeport', 1055209321122),
]

export const coordinators = [
    { name: 'Tovi Karsk', character_id: 634915984, actions: [remove('Tovi Karsk', { user_id: 1 })] },
]
