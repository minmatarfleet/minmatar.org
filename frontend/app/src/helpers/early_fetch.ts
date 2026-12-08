/**
 * Starts a partial's data fetch before its gate check is awaited, so the
 * API call runs while the gates load instead of after them (#3529):
 *
 *     const schedule_promise = start_early(fetch_fleet_schedule(auth_token))
 *     const gates = await get_gates(Astro)
 *     if (!can(gates, 'fleets.view'))
 *         return HTTP_403_Forbidden()
 *     const schedule = await schedule_promise   // throws as the fetch would
 *
 * The promise is returned unchanged: awaiting it still throws the fetch's
 * error, so the partial keeps its own error handling. The no-op catch only
 * stops Node reporting an unhandled rejection when a denied pilot's fetch
 * fails and nothing awaits it.
 *
 * Start it only after the signed-in check, and never render the result
 * before the gate passes. A denied pilot's requests have already been made
 * by then (up to three for the fleet schedule) and their answers are
 * discarded; the API applies its own access rules to each.
 * docs/auth/frontend-feature-gating.md.
 */
export function start_early<T>(promise:Promise<T>):Promise<T> {
    promise.catch(() => null)
    return promise
}
