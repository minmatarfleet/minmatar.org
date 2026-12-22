import type { APIRoute } from 'astro'
import { new_report_logger, summarise_report } from '@helpers/csp'

const log_violation = new_report_logger()
const MAX_BODY = 16 * 1024

/** Browsers post Content-Security-Policy violation reports here (helpers/csp.ts). */
export const POST: APIRoute = async ({ request }) => {
    const text = (await request.text()).slice(0, MAX_BODY)
    try {
        const violation = summarise_report(JSON.parse(text))
        if (violation) log_violation(violation)
    } catch {
        // Not a report: nothing to log.
    }
    return new Response(null, { status: 204 })
}
