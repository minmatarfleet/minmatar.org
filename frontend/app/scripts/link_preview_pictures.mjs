/**
 * Draws the ready-made link pictures into public/images/link-previews, from
 * src/data/link_previews.ts, the guides and the past campaigns
 * (docs/link-previews.md). Run it after changing one of their names or covers:
 *
 *     node scripts/link_preview_pictures.mjs [market guides/bookmarks …]
 */
import { mkdirSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import sharp from 'sharp'
import { createServer } from 'vite'

const APP = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const IMAGES = path.join(APP, 'public/images')
const OUT = path.join(IMAGES, 'link-previews')

const vite = await createServer({
    root: APP,
    configFile: path.join(APP, 'vitest.config.ts'),
    server: { middlewareMode: true, watch: null, hmr: false },
    appType: 'custom',
    logLevel: 'error',
})

/** A ship cut out of its background goes over the red cloud of our corporations' slides. */
async function art_for(file) {
    const image = path.join(IMAGES, file)
    if (!file.startsWith('corporations/') || !file.endsWith('.png')) return image
    const cloud = await sharp(path.join(IMAGES, 'corporations/nebula.png')).resize(960, 960).toBuffer()
    const ship = await sharp(image).resize(760, 560, { fit: 'inside' }).toBuffer({ resolveWithObject: true })
    return await sharp({ create: { width: 960, height: 630, channels: 3, background: '#0d0d0d' } })
        .composite([
            { input: await sharp(cloud).extract({ left: 0, top: 165, width: 960, height: 630 }).toBuffer(), left: 0, top: 0 },
            { input: ship.data, left: 950 - ship.info.width, top: Math.round((630 - ship.info.height) / 2) },
        ])
        .png()
        .toBuffer()
}

try {
    const { ready_made_pictures } = await vite.ssrLoadModule('/src/helpers/link_preview.ts')
    const { draw_link_picture, picture_files } = await vite.ssrLoadModule('/src/helpers/link_picture.ts')
    const { useTranslations } = await vite.ssrLoadModule('/src/i18n/utils.ts')
    const wanted = process.argv.slice(2)
    const drawn = new Set()
    for (const { file, name, line, art, art_width } of ready_made_pictures(useTranslations('en'))) {
        if (drawn.has(file) || (wanted.length > 0 && !wanted.includes(file))) continue
        drawn.add(file)
        const picture = await draw_link_picture(
            { name, line, art: { kind: 'cover', image: await art_for(art), width: art_width } },
            picture_files(path.join(APP, 'public')),
        )
        const target = path.join(OUT, `${file}.jpg`)
        mkdirSync(path.dirname(target), { recursive: true })
        writeFileSync(target, picture)
    }
    console.log(`${drawn.size} pictures`)
} finally {
    await vite.close()
}
