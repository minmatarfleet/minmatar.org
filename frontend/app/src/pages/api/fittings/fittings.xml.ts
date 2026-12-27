import type { APIRoute } from 'astro'
import { get_fittings_xml } from '@helpers/api.minmatar.org/ships'

// The fits as one XML file for pyfa and EVE (#3984). Public, like the fittings page.
export const GET: APIRoute = async ({ url }) => {
    const ids = url.searchParams.getAll('ids').map(Number)
    if (!ids.every((id) => Number.isSafeInteger(id) && id > 0))
        return new Response('Not found', { status: 404 })

    let xml: string | null = null
    try {
        xml = await get_fittings_xml(ids)
    } catch (error) {
        console.error(error)
        return new Response('The fits could not be downloaded. Try again in a minute.', { status: 502 })
    }
    if (!xml)
        return new Response('Those fits are gone. Reload the fittings page and try again.', { status: 404 })

    const stamp = new Date().toISOString().slice(0, 10).replaceAll('-', '')
    return new Response(xml, {
        status: 200,
        headers: {
            'Content-Type': 'application/xml; charset=utf-8',
            'Content-Disposition': `attachment; filename="minmatar-fleet-fits-${stamp}.xml"`,
            'Cache-Control': 'no-store',
        },
    })
}
