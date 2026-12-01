import type { APIRoute } from 'astro'
import { get_mentor_calendar_ics } from '@helpers/api.minmatar.org/mentors'

// A booked mentor class as an .ics file (#3191). The key in the link is the
// access check (the API verifies it), so the link from a Discord DM works
// without a login. This route only passes the file through.
export const GET: APIRoute = async ({ url }) => {
    const request_id = Number.parseInt(url.searchParams.get('request') ?? '', 10)
    const key = url.searchParams.get('key') ?? ''
    let ics: string | null = null
    try {
        ics = request_id && key ? await get_mentor_calendar_ics(request_id, key) : null
    } catch (error) {
        console.error(error)
        return new Response('The calendar file could not be made. Try again in a minute.', { status: 502 })
    }
    if (!ics)
        return new Response('Not found', { status: 404 })

    return new Response(ics, {
        status: 200,
        headers: {
            'Content-Type': 'text/calendar; charset=utf-8',
            'Content-Disposition': `attachment; filename="mentor-class-${request_id}.ics"`,
            'Cache-Control': 'no-store',
        },
    })
}
