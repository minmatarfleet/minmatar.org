import { can, type GateContext } from '@helpers/gates'
import { get_campaign_hosts } from '@helpers/api.minmatar.org/fleets'
import { get_publishable_groups } from '@helpers/api.minmatar.org/tribes'

/**
 * Whether the fleet pages show Schedule fleet: the viewer may schedule alliance
 * fleets, a tribe group's, or a campaign's. Mirrors who /fleets/add/ accepts.
 * A failed lookup counts as none.
 */
export async function can_schedule_fleets(auth_token:string, gates:GateContext) {
    if (can(gates, 'fleets.create'))
        return true

    const results = await Promise.allSettled([
        get_publishable_groups(auth_token, 'fleet'),
        get_campaign_hosts(auth_token),
    ])

    return results.some((result) => {
        if (result.status === 'fulfilled') return result.value.length > 0
        console.log(`Skipping fleet host lookup: ${result.reason?.message}`)
        return false
    })
}
