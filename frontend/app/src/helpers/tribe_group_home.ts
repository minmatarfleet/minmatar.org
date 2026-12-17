/**
 * Find the tribe a group lives in now, for links made before it moved
 * (docs/tribes/moving-groups.md). Groups keep their id when they move tribe,
 * so `/alliance/tribes/<old tribe>/<group>/` can redirect to the new tribe.
 * The fetchers are passed in so the rule is unit tested.
 */
type TribeRef = { id: number }
type GroupRef = { id: number }

export async function find_group_tribe_id(
    group_id: number,
    list_tribes: () => Promise<TribeRef[]>,
    list_groups: (tribe_id: number) => Promise<GroupRef[]>,
): Promise<number | null> {
    const tribes = await list_tribes().catch(() => [] as TribeRef[])
    for (const tribe of tribes) {
        const groups = await list_groups(tribe.id).catch(() => [] as GroupRef[])
        if (groups.some((group) => group.id === group_id)) return tribe.id
    }
    return null
}

/** Where a stale group link should go, or null to keep the 404. */
export function moved_group_path(
    requested_tribe_id: number,
    home_tribe_id: number | null,
    group_id: number,
): string | null {
    if (home_tribe_id === null || home_tribe_id === requested_tribe_id) return null
    return `/alliance/tribes/${home_tribe_id}/${group_id}/`
}
