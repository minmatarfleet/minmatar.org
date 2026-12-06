/**
 * A page link that credits `user_id` as the referrer. `ref` joins any query
 * the page already has (e.g. `/alliance/tribes/?tribe=capitals`) instead of
 * adding a second `?`, which lost the referral (#3453). Works on absolute
 * and relative links alike.
 */
export function referral_url(page_url:string, user_id:number | string | undefined) {
    const hash_at = page_url.indexOf('#')
    const hash = hash_at < 0 ? '' : page_url.slice(hash_at)
    const without_hash = hash_at < 0 ? page_url : page_url.slice(0, hash_at)

    const query_at = without_hash.indexOf('?')
    const path = query_at < 0 ? without_hash : without_hash.slice(0, query_at)
    const params = new URLSearchParams(query_at < 0 ? '' : without_hash.slice(query_at + 1))
    params.set('ref', String(user_id ?? ''))

    return `${path}?${params.toString()}${hash}`
}
