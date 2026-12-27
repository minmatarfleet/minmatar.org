/**
 * Draws a link picture, 1200 by 630: our logo and name, the page's name, one
 * small line, and art on the right (docs/link-previews.md). Used by
 * scripts/link_preview_pictures.mjs and scripts/link_preview_item_pictures.mjs.
 */
import path from 'node:path'

import sharp, { type OverlayOptions } from 'sharp'

import { PICTURE_HEIGHT, PICTURE_WIDTH } from '@helpers/link_picture_size'

// --background, --highlight and --foreground: a picture can't read the tokens.
const BACKGROUND = '#0d0d0d'
const WHITE = '#ffffff'
const YELLOW = '#f1d9a0'

const LEFT = 64
const TOP = 56
const BRAND_LOGO = 72
const BRAND_NAME = 'MINMATAR FLEET'
const LINE_SIZE = 34
const LINE_BOTTOM = 52
const TAGLINE_SIZE = 42
const MAX_LINES = 3

/** Where the fonts and our logo are on disk. */
export interface PictureFiles {
    /** Norwester, as a .ttf: the text renderer can't read .woff2. */
    heading_font:   string
    /** Montserrat at weight 600, as a .ttf. */
    text_font:      string
    logo:           string
}

/** `public_dir`: public, or dist/client in the built site. */
export const picture_files = (public_dir: string): PictureFiles => ({
    heading_font: path.join(public_dir, 'fonts/norwester.ttf'),
    text_font: path.join(public_dir, 'fonts/montserrat-600.ttf'),
    logo: path.join(public_dir, 'images/fleet-logo.png'),
})

export interface LinkPicture {
    name:       string
    line:       string
    art:
        /** A cover: drawn on the right, `width` wide, fading out under the words. */
        | { kind: 'cover', image: Buffer | string, width?: number }
        /** A picture that is already 1200 by 630, with its words' side empty. */
        | { kind: 'full', image: Buffer | string }
        /** Up to four ships in a grid. */
        | { kind: 'ships', images: Buffer[] }
    /** The corporation's own logo and tagline, above and below its name. */
    corporation?: { logo?: Buffer | null, tagline?: string | null }
}

interface Drawn { image: Buffer, width: number, height: number }

const escape_markup = (text: string) => text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')

async function draw_text(text: string, font: string, fontfile: string, size: number, color: string): Promise<Drawn> {
    const { data, info } = await sharp({
        text: {
            text: `<span foreground="${color}">${escape_markup(text)}</span>`,
            font: `${font} ${size}`,
            fontfile,
            dpi: 72,
            rgba: true,
        },
    }).png().toBuffer({ resolveWithObject: true })
    return { image: data, width: info.width, height: info.height }
}

/** Words into lines no wider than `max`; a word that is wider gets its own. */
async function wrap(words: string[], max: number, measure: (text: string) => Promise<number>): Promise<string[]> {
    const lines: string[] = []
    for (const word of words) {
        const longer = lines.length ? `${lines[lines.length - 1]} ${word}` : word
        if (lines.length && await measure(longer) <= max) lines[lines.length - 1] = longer
        else lines.push(word)
    }
    return lines
}

/**
 * The name in the largest size that fits three lines. `sizes` go from large to
 * small; at the smallest, what doesn't fit is cut with an ellipsis.
 */
export async function fit_name(
    name: string,
    sizes: readonly number[],
    max: number,
    measure: (text: string, size: number) => Promise<number>,
): Promise<{ lines: string[], size: number }> {
    // A dash or a slash stays with the word before it.
    const words = name.toUpperCase().trim().replace(/\s+/g, ' ').replace(/ ([-–—/&·])(?= )/g, '\u00a0$1').split(' ')
    for (const size of sizes) {
        const lines = await wrap(words, max, (text) => measure(text, size))
        const widths = await Promise.all(lines.map((line) => measure(line, size)))
        if (lines.length <= MAX_LINES && widths.every((width) => width <= max)) return { lines, size }
    }
    const size = sizes[sizes.length - 1]
    const wrapped = await wrap(words, max, (text) => measure(text, size))
    const lines = wrapped.slice(0, MAX_LINES)
    if (wrapped.length > MAX_LINES) lines[MAX_LINES - 1] += '…'
    for (const [index, line] of lines.entries()) {
        let cut = line
        while (cut.length > 2 && await measure(cut, size) > max) cut = `${cut.replace(/…$/, '').slice(0, -1).trimEnd()}…`
        lines[index] = cut
    }
    return { lines, size }
}

const COVER_WIDTH = 960

/** Dark where the cover starts, clear about half the picture further on. */
function cover_fade(width: number): Buffer {
    const edge = 1 - width / PICTURE_WIDTH
    return Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${PICTURE_WIDTH}" height="${PICTURE_HEIGHT}">
        <defs>
            <linearGradient id="side"><stop offset="${edge}" stop-color="${BACKGROUND}"/><stop offset="${edge + 0.18}" stop-color="${BACKGROUND}" stop-opacity="0.72"/><stop offset="${Math.min(edge + 0.48, 1)}" stop-color="${BACKGROUND}" stop-opacity="0"/></linearGradient>
            <linearGradient id="foot" x2="0" y2="1"><stop offset="0.7" stop-color="${BACKGROUND}" stop-opacity="0"/><stop offset="1" stop-color="${BACKGROUND}" stop-opacity="0.55"/></linearGradient>
        </defs>
        <rect width="100%" height="100%" fill="url(#side)"/><rect width="100%" height="100%" fill="url(#foot)"/>
    </svg>`)
}

const GRID_LEFT = 560
const GRID_WIDTH = PICTURE_WIDTH - GRID_LEFT

/** Each ship's place in the grid: one fills it, three are one tall and two small. */
export function ship_cells(count: number): { left: number, top: number, width: number, height: number }[] {
    const half_width = GRID_WIDTH / 2
    const half_height = PICTURE_HEIGHT / 2
    const right = GRID_LEFT + half_width
    if (count <= 1) return [{ left: GRID_LEFT, top: 0, width: GRID_WIDTH, height: PICTURE_HEIGHT }].slice(0, count)
    const tall = (left: number) => ({ left, top: 0, width: half_width, height: PICTURE_HEIGHT })
    const small = (left: number, top: number) => ({ left, top, width: half_width, height: half_height })
    if (count === 2) return [tall(GRID_LEFT), tall(right)]
    if (count === 3) return [tall(GRID_LEFT), small(right, 0), small(right, half_height)]
    return [small(GRID_LEFT, 0), small(right, 0), small(GRID_LEFT, half_height), small(right, half_height)]
}

const grid_fade = Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${PICTURE_WIDTH}" height="${PICTURE_HEIGHT}">
    <defs><linearGradient id="side"><stop offset="0.466" stop-color="${BACKGROUND}"/><stop offset="0.72" stop-color="${BACKGROUND}" stop-opacity="0"/></linearGradient></defs>
    <rect width="100%" height="100%" fill="url(#side)"/>
</svg>`)

async function draw_art(art: LinkPicture['art']): Promise<OverlayOptions[]> {
    if (art.kind === 'full') return [{ input: art.image, left: 0, top: 0 }]
    if (art.kind === 'cover') {
        const width = art.width ?? COVER_WIDTH
        const image = await sharp(art.image).resize(width, PICTURE_HEIGHT, { fit: 'cover' }).toBuffer()
        return [{ input: image, left: PICTURE_WIDTH - width, top: 0 }, { input: cover_fade(width), left: 0, top: 0 }]
    }
    const images = art.images.slice(0, 4)
    const ships = await Promise.all(ship_cells(images.length).map(async ({ left, top, width, height }, index) => ({
        input: await sharp(images[index]).resize(width, height, { fit: 'cover' }).toBuffer(),
        left,
        top,
    })))
    return [...ships, { input: grid_fade, left: 0, top: 0 }]
}

export async function draw_link_picture(picture: LinkPicture, files: PictureFiles): Promise<Buffer> {
    const heading = (text: string, size: number, color: string) => draw_text(text, 'Norwester', files.heading_font, size, color)
    const measure = async (text: string, size: number) => (await heading(text, size, WHITE)).width

    const { corporation } = picture
    const fit = async (max: number) => fit_name(picture.name, corporation ? [96, 74, 60, 48, 40] : [112, 96, 80, 64, 52, 44], max, measure)
    const [name, brand, line, tagline, logo, art] = await Promise.all([
        fit(corporation ? 540 : 660),
        heading(BRAND_NAME, 44, YELLOW),
        draw_text(picture.line, 'Montserrat SemiBold 600', files.text_font, LINE_SIZE, YELLOW),
        corporation?.tagline?.trim() ? heading(corporation.tagline.trim().toUpperCase(), TAGLINE_SIZE, YELLOW) : null,
        sharp(files.logo).resize(BRAND_LOGO, BRAND_LOGO).png().toBuffer(),
        draw_art(picture.art),
    ])
    // A short name next to a slide's art goes over two lines, clear of the ships.
    if (corporation && name.lines.length === 1 && name.lines[0].includes(' ')) {
        const width = await measure(name.lines[0], name.size)
        if (width > 400) name.lines = (await fit(width - 1)).lines
    }
    // Three lines are drawn smaller, to leave room for the logo above them.
    const size = corporation && name.lines.length === MAX_LINES ? Math.min(name.size, 74) : name.size
    const lines = await Promise.all(name.lines.map((text) => heading(text, size, WHITE)))
    const cap_height = (await heading('H', size, WHITE)).height

    const layers: OverlayOptions[] = [
        ...art,
        { input: logo, left: LEFT, top: TOP },
        { input: brand.image, left: LEFT + BRAND_LOGO + 20, top: TOP + Math.round((BRAND_LOGO - brand.height) / 2) },
    ]

    // From the bottom up: the small line, the tagline, the name, the logo.
    let top = PICTURE_HEIGHT - LINE_BOTTOM - LINE_SIZE
    layers.push({ input: line.image, left: LEFT, top: top })
    if (tagline) {
        top -= 16 + tagline.height
        layers.push({ input: tagline.image, left: LEFT, top })
    }
    top -= tagline ? 14 : 26
    for (const drawn of [...lines].reverse()) {
        top -= cap_height
        layers.push({ input: drawn.image, left: LEFT, top })
        top -= Math.round(size * 0.14)
    }
    if (corporation?.logo) {
        const height = lines.length === MAX_LINES ? 88 : 104
        const image = await sharp(corporation.logo).resize(height, height, { fit: 'inside' }).png().toBuffer()
        layers.push({ input: image, left: LEFT, top: Math.max(TOP + BRAND_LOGO + 8, top - height - 10) })
    }

    return await sharp({ create: { width: PICTURE_WIDTH, height: PICTURE_HEIGHT, channels: 3, background: BACKGROUND } })
        .composite(layers)
        .jpeg({ quality: 84, mozjpeg: true })
        .toBuffer()
}
