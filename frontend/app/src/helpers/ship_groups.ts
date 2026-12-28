/**
 * EVE ship groups (SDE invGroups.groupName, category Ships), in the order the
 * fittings page, fitting finder and fleet pickers list them.
 *
 * One table for every frontend use: list order, the doctrine size bucket
 * and the group icon. Names must match the SDE
 * exactly (testing/helpers/ship_groups.test.ts checks them).
 */

export const SHIP_SIZES = [
    'frigate',
    'destroyer',
    'cruiser',
    'battlecruiser',
    'battleship',
    'capital',
    'supercapital',
] as const

export type ShipSize = typeof SHIP_SIZES[number]

export interface ShipGroup {
    group: string
    /**
     * Doctrine sort bucket. Mining and industrial hulls sit with the combat
     * hulls of their size here, but after the titans in the list order.
     */
    size: ShipSize
    /** File in /images/icons/ships/, or null for no icon. */
    icon: string | null
    /** Counts as a capital hull in fleet compositions. */
    capital?: boolean
}

const group = (
    name: string,
    size: ShipSize,
    icon: string | null,
    capital = false,
): ShipGroup => ({ group: name, size, icon, capital })

export const SHIP_GROUPS: readonly ShipGroup[] = [
    group('Frigate', 'frigate', 'Isis_frigate.png'),
    group('Electronic Attack Ship', 'frigate', 'Isis_frigate.png'),
    group('Assault Frigate', 'frigate', 'Isis_frigate.png'),
    group('Logistics Frigate', 'frigate', 'Isis_frigate.png'),
    group('Covert Ops', 'frigate', 'Isis_frigate.png'),
    group('Stealth Bomber', 'frigate', 'Isis_frigate.png'),
    group('Interceptor', 'frigate', 'Isis_frigate.png'),
    group('Destroyer', 'destroyer', 'Isis_destroyer.png'),
    group('Interdictor', 'destroyer', 'Isis_destroyer.png'),
    group('Command Destroyer', 'destroyer', 'Isis_destroyer.png'),
    group('Tactical Destroyer', 'destroyer', 'Isis_destroyer.png'),
    group('Cruiser', 'cruiser', 'Isis_cruiser.png'),
    group('Heavy Assault Cruiser', 'cruiser', 'Isis_cruiser.png'),
    group('Heavy Interdiction Cruiser', 'cruiser', 'Isis_cruiser.png'),
    group('Logistics', 'cruiser', 'Isis_cruiser.png'),
    group('Strategic Cruiser', 'cruiser', 'Isis_cruiser.png'),
    group('Force Recon Ship', 'cruiser', 'Isis_cruiser.png'),
    group('Combat Recon Ship', 'cruiser', 'Isis_cruiser.png'),
    group('Flag Cruiser', 'cruiser', 'Isis_cruiser.png'),
    group('Combat Battlecruiser', 'battlecruiser', 'Isis_battlecruiser.png'),
    group('Attack Battlecruiser', 'battlecruiser', 'Isis_battlecruiser.png'),
    group('Command Ship', 'battlecruiser', 'Isis_battlecruiser.png'),
    group('Battleship', 'battleship', 'Isis_battleship.png'),
    group('Marauder', 'battleship', 'Isis_battleship.png'),
    group('Black Ops', 'battleship', 'Isis_battleship.png'),
    group('Dreadnought', 'capital', 'Isis_capital.png', true),
    group('Lancer Dreadnought', 'capital', 'Isis_capital.png', true),
    group('Carrier', 'capital', 'Isis_supercapital.png', true),
    group('Force Auxiliary', 'capital', 'Isis_supercapital.png', true),
    group('Supercarrier', 'supercapital', 'Isis_supercarrier.png', true),
    group('Titan', 'supercapital', 'Isis_titan.png', true),
    group('Expedition Frigate', 'frigate', 'Isis_miningfrigate.png'),
    group('Mining Barge', 'cruiser', 'Isis_miningbarge.png'),
    group('Exhumer', 'cruiser', 'Isis_miningbarge.png'),
    group('Hauler', 'cruiser', 'Isis_industrial.png'),
    group('Blockade Runner', 'battleship', 'Isis_industrial.png'),
    group('Deep Space Transport', 'battleship', 'Isis_industrial.png'),
    group('Freighter', 'capital', 'Isis_industrial.png', true),
    group('Jump Freighter', 'capital', 'Isis_freighter.png', true),
    group('Industrial Command Ship', 'capital', 'Isis_industrialcommand.png'),
    group('Capital Industrial Ship', 'capital', 'Isis_industrialcommand.png', true),
    group('Corvette', 'frigate', null),
    group('Shuttle', 'frigate', null),
    group('Prototype Exploration Ship', 'frigate', null),
    group('Capsule', 'frigate', null),
]

const BY_NAME = new Map(SHIP_GROUPS.map((entry, index) => [entry.group, { ...entry, index }]))

/** Group names in list order. */
export const SHIP_GROUP_NAMES: readonly string[] = SHIP_GROUPS.map(entry => entry.group)

/** Position in the list order; unknown groups sort first (-1), as before. */
export const ship_group_index = (name: string | null | undefined): number =>
    BY_NAME.get(name ?? '')?.index ?? -1

/** Doctrine size bucket (0 = frigate ... 6 = supercapital), or null when unknown. */
export const ship_size_rank = (name: string | null | undefined): number | null => {
    const entry = BY_NAME.get(name ?? '')
    return entry ? SHIP_SIZES.indexOf(entry.size) : null
}

/** The icon of a size: that of its first group. */
export const ship_size_icon = (size: ShipSize): string | null =>
    SHIP_GROUPS.find((entry) => entry.size === size)?.icon ?? null

export const is_capital_group = (name: string | null | undefined): boolean =>
    BY_NAME.get(name ?? '')?.capital ?? false
