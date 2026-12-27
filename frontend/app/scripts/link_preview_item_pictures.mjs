/**
 * Draws the link pictures of every corporation on Our corporations, every
 * doctrine and every campaign that isn't a secret, from what the live site says
 * about them, into public/images/link-previews (docs/link-previews.md). Run it
 * after one was added or renamed, or after changing a corporation's slide:
 *
 *     node scripts/link_preview_item_pictures.mjs                    # all of them
 *     node scripts/link_preview_item_pictures.mjs corporations       # one kind
 *     node scripts/link_preview_item_pictures.mjs doctrines/13       # one
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'

import { with_corporation_art } from './link_preview_art.mjs'

const APP = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const PUBLIC = path.join(APP, 'public')
const OUT = path.join(PUBLIC, 'images/link-previews')
const LIST = path.join(APP, 'src/json/item_link_pictures.json')
const API = process.env.LINK_PREVIEW_API ?? 'https://api.minmatar.org'
const DOCTRINES_COVER = '/images/doctrines-cover.jpg'
const CAMPAIGN_COVER = '/images/providence-campaign.webp'

const wanted = process.argv.slice(2)
const wants = (kind, id) => wanted.length === 0 || wanted.includes(kind) || wanted.includes(`${kind}/${id}`)
const wants_kind = (kind) => wanted.length === 0 || wanted.some((name) => name.split('/')[0] === kind)

async function eve_image(url) {
    const response = await fetch(url, { signal: AbortSignal.timeout(20_000) })
    if (!response.ok) throw new Error(`${url}: ${response.status}`)
    return Buffer.from(await response.arrayBuffer())
}

const vite = await createServer({
    root: APP,
    configFile: path.join(APP, 'vitest.config.ts'),
    server: { middlewareMode: true, watch: null, hmr: false },
    appType: 'custom',
    logLevel: 'error',
    // The website's own code asks the live site, not the build's placeholder.
    plugins: [{
        name: 'live-api',
        enforce: 'pre',
        transform: (code) => code.includes('import.meta.env.API_URL') ? code.replaceAll('import.meta.env.API_URL', JSON.stringify(API)) : undefined,
    }],
})

const names = JSON.parse(readFileSync(LIST, 'utf8'))
let drawn = 0

try {
    const { draw_link_picture, picture_files } = await vite.ssrLoadModule('/src/helpers/link_picture.ts')
    const { ITEM_PICTURE_LINES, doctrine_ships } = await vite.ssrLoadModule('/src/helpers/item_pictures.ts')
    const { get_corporation_logo, get_type_render } = await vite.ssrLoadModule('/src/helpers/eve_image.ts')
    const { useTranslations } = await vite.ssrLoadModule('/src/i18n/utils.ts')
    const t = useTranslations('en')

    async function save(kind, id, name, art, corporation) {
        const picture = await draw_link_picture({ name, line: t(ITEM_PICTURE_LINES[kind]), art, corporation }, picture_files(PUBLIC))
        const target = path.join(OUT, kind, `${id}.jpg`)
        mkdirSync(path.dirname(target), { recursive: true })
        writeFileSync(target, picture)
        names[kind][id] = name
        drawn += 1
    }

    if (wants_kind('corporations')) {
        const { get_corporations_list } = await vite.ssrLoadModule('/src/helpers/fetching/corporations.ts')
        const { showcase_corporations } = await vite.ssrLoadModule('/src/helpers/corporations/showcase.ts')
        const corporations = showcase_corporations(await get_corporations_list('alliance'))
        await with_corporation_art(async (art_of) => {
            for (const { corporation_id: id, corporation_name: name, tagline } of corporations) {
                if (!wants('corporations', id)) continue
                const logo = await eve_image(get_corporation_logo(id, 256))
                await save('corporations', id, name, { kind: 'full', image: await art_of(name) }, { logo, tagline })
            }
        })
    }

    if (wants_kind('doctrines')) {
        const { get_doctrines } = await vite.ssrLoadModule('/src/helpers/api.minmatar.org/doctrines.ts')
        for (const doctrine of await get_doctrines()) {
            if (!wants('doctrines', doctrine.id)) continue
            const images = await Promise.all(doctrine_ships(doctrine).map((ship_id) => eve_image(get_type_render(ship_id, 512))))
            await save('doctrines', doctrine.id, doctrine.name, images.length > 0
                ? { kind: 'ships', images }
                : { kind: 'cover', image: path.join(PUBLIC, DOCTRINES_COVER) })
        }
    }

    if (wants_kind('campaigns')) {
        // Read signed out, so a secret campaign can't get a picture.
        const { get_campaign, get_disclosed_campaigns } = await vite.ssrLoadModule('/src/helpers/api.minmatar.org/campaigns.ts')
        const named = wanted.filter((item) => item.startsWith('campaigns/')).map((item) => item.slice('campaigns/'.length))
        const slugs = named.length > 0 ? named : (await get_disclosed_campaigns()).map(({ slug }) => slug)
        for (const slug of slugs) {
            const { name, cover_image_url, undisclosed } = await get_campaign(slug)
            if (undisclosed) continue
            // Only a cover of ours: an address on another site isn't fetched.
            const own = cover_image_url?.startsWith('/images/') && existsSync(path.join(PUBLIC, cover_image_url))
            await save('campaigns', slug, name, { kind: 'cover', image: path.join(PUBLIC, own ? cover_image_url : CAMPAIGN_COVER) })
        }
    }
} finally {
    writeFileSync(LIST, `${JSON.stringify(names, null, 4)}\n`)
    await vite.close()
}
console.log(`${drawn} pictures`)
