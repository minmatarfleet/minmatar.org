/**
 * The art of a corporation's link picture: its slide on Our corporations, with
 * the CEO and ships where the slide's animation ends (docs/link-previews.md).
 */
import { readFileSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'
import * as sass from 'sass'

import { launch_chromium } from '../testing/helpers/browser.mjs'

const APP = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const PUBLIC = path.join(APP, 'public')
const BLOCKS = path.join(APP, 'src/components/blocks')

const WIDTH = 1200
const HEIGHT = 630

const showcase = readFileSync(path.join(BLOCKS, 'CorporationShowcaseSlide.astro'), 'utf8')
const files = new Map([...showcase.matchAll(/import (\w+) from '@components\/blocks\/(\w+)\.astro'/g)].map(([, name, file]) => [name, file]))
/** The slide file of each corporation that has one, by the corporation's name. */
const slides = new Map([...showcase.matchAll(/^ {4}'([^']+)': (\w+),$/gm)].map(([, name, component]) => [name, files.get(component)]))

const as_data_url = (url) => {
    const type = url.endsWith('.webp') ? 'webp' : url.endsWith('.png') ? 'png' : 'jpeg'
    return `data:image/${type};base64,${readFileSync(path.join(PUBLIC, url)).toString('base64')}`
}

function page_for(file) {
    const source = readFileSync(path.join(BLOCKS, `${file}.astro`), 'utf8')
    const id = source.match(/<CorporationSlide\s[^>]*?id=["']([^"']+)["']/s)?.[1]
    const ceo = source.match(/ceo_image=["']([^"']+)["']/)?.[1]
    if (!id || !ceo) throw new Error(`${file}: no slide id or ceo_image`)
    const ships = [...source.matchAll(/<img\s[^>]*?slot="ships"[^>]*?>/gs)].map(([tag]) => ({
        classes: (tag.match(/class="([^"]*)"/)?.[1] ?? '').replace(/[[\]]/g, ' '),
        src: tag.match(/src=["']([^"']+)["']/)?.[1],
    }))
    const css = [...source.matchAll(/<style[^>]*>(.*?)<\/style>/gs)]
        .map(([, scss]) => sass.compileString(scss).css)
        .join('\n')
    return `<!doctype html><style>
        body { margin: 0; background: #0d0d0d; width: ${WIDTH}px; height: ${HEIGHT}px; position: relative; overflow: hidden; }
        #stage { position: absolute; right: 40px; top: 0; width: ${HEIGHT}px; height: ${HEIGHT}px; transform: scaleX(-1); display: flex; }
        .nebula { position: absolute; width: 100%; }
        .ceo { position: relative; z-index: 10; height: 99%; filter: drop-shadow(0 0 0 black) drop-shadow(0 0 0 black); }
        .ceo img { height: 100%; width: auto; mask-image: linear-gradient(to bottom, black 70%, transparent 95%); }
        ${css}
        </style>
        <div class="swiper-slide-active"><div id="${id}"><div id="stage">
            <img class="nebula" src="${as_data_url('/images/corporations/nebula.png')}">
            <div class="ceo"><img src="${as_data_url(ceo)}"></div>
            ${ships.map(({ classes, src }) => `<img class="${classes}" src="${as_data_url(src)}">`).join('')}
        </div></div></div>`
}

// The slide of a corporation with no art of its own (CorporationSilhouetteSlide).
const silhouettes = `<!doctype html><style>
    body { margin: 0; background: #0d0d0d; width: ${WIDTH}px; height: ${HEIGHT}px; position: relative; overflow: hidden; }
    #stage { position: absolute; right: 40px; top: 0; width: ${HEIGHT}px; height: ${HEIGHT}px; transform: scaleX(-1); display: flex; }
    .nebula { position: absolute; width: 100%; }
    .people { position: relative; align-self: flex-end; width: 100%; filter: drop-shadow(0 0 1px #f1d9a0); mask-image: linear-gradient(to bottom, black 60%, transparent 95%); }
    </style>
    <div id="stage">
        <img class="nebula" src="${as_data_url('/images/corporations/nebula.png')}">
        <img class="people" src="${as_data_url('/images/corporations/fleet/ceos.png')}">
    </div>`

/** Calls `draw` with a function that gives a corporation's art, 1200 by 630, by its name. */
export async function with_corporation_art(draw) {
    const browser = await launch_chromium(chromium)
    try {
        const page = await browser.newPage({ viewport: { width: WIDTH, height: HEIGHT } })
        await draw(async (name) => {
            const file = slides.get(name)
            await page.setContent(file ? page_for(file) : silhouettes, { waitUntil: 'load' })
            await page.evaluate(() => document.getAnimations().forEach((animation) => animation.finish()))
            return await page.screenshot({ type: 'png' })
        })
    } finally {
        await browser.close()
    }
}
