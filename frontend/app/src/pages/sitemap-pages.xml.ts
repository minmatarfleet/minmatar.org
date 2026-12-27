import type { APIRoute } from 'astro'

import {
    buildUrlsetXml,
    get_item_paths,
    getPublicSitemapPagePaths,
    getSitemapOrigin,
    XML_RESPONSE_HEADERS,
} from '@helpers/sitemap_xml'

export const prerender = false

export const GET: APIRoute = async ({ request }) => {
    const origin = getSitemapOrigin(request)
    const entries = [...getPublicSitemapPagePaths(), ...await get_item_paths()].map((path) => ({
        loc: new URL(path, `${origin}/`).href,
    }))

    return new Response(buildUrlsetXml(entries), { headers: XML_RESPONSE_HEADERS })
}
