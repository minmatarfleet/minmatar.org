/**
 * The visitor's address, passed on to the API so its per-visitor limits count
 * visitors and not the website's own server. The API reads it with
 * `backend/app/client_ip.py`; this picks the same entry of the chain, so what
 * a visitor writes into the header themselves is never passed on.
 */
export function forwarded_for(request: Request): Record<string, string> {
    const chain = (request.headers.get('x-forwarded-for') ?? '').split(',').map((entry) => entry.trim()).filter(Boolean)
    if (chain.length === 0)
        return {}
    // The proxies in front of the website, each of which appends one entry.
    const hops = Math.max(1, Number(process.env.TRUSTED_PROXY_COUNT ?? 1) + Number(process.env.EDGE_PROXY_HOPS ?? 0))
    return { 'X-Forwarded-For': chain[Math.max(0, chain.length - hops)] }
}

/** The visitor's address as one value (referral and click counts), or '' when no header names it. */
export function client_ip(request: Request): string {
    return forwarded_for(request)['X-Forwarded-For']
        || request.headers.get('cf-connecting-ip')
        || request.headers.get('remote-addr')
        || ''
}
