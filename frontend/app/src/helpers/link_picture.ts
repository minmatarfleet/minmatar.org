/**
 * Draws a link picture, 1200 by 630: our logo and name, the page's name, one
 * small line, and art on the right (docs/link-previews.md). Used by
 * scripts/link_preview_pictures.mjs.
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
const MAX_LINES = 3
const NAME_SIZES = [112, 96, 80, 64, 52, 44]
const NAME_WIDTH = 660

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
    /** A cover: drawn on the right, `width` wide, fading out under the words. */
    art:        { image: Buffer | string, width?: number }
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

async function draw_art({ image, width = COVER_WIDTH }: LinkPicture['art']): Promise<OverlayOptions[]> {
    const cover = await sharp(image).resize(width, PICTURE_HEIGHT, { fit: 'cover' }).toBuffer()
    return [{ input: cover, left: PICTURE_WIDTH - width, top: 0 }, { input: cover_fade(width), left: 0, top: 0 }]
}

export async function draw_link_picture(picture: LinkPicture, files: PictureFiles): Promise<Buffer> {
    const heading = (text: string, size: number, color: string) => draw_text(text, 'Norwester', files.heading_font, size, color)
    const measure = async (text: string, size: number) => (await heading(text, size, WHITE)).width

    const [name, brand, line, logo, art] = await Promise.all([
        fit_name(picture.name, NAME_SIZES, NAME_WIDTH, measure),
        heading(BRAND_NAME, 44, YELLOW),
        draw_text(picture.line, 'Montserrat SemiBold 600', files.text_font, LINE_SIZE, YELLOW),
        sharp(files.logo).resize(BRAND_LOGO, BRAND_LOGO).png().toBuffer(),
        draw_art(picture.art),
    ])
    const lines = await Promise.all(name.lines.map((text) => heading(text, name.size, WHITE)))
    const cap_height = (await heading('H', name.size, WHITE)).height

    const layers: OverlayOptions[] = [
        ...art,
        { input: logo, left: LEFT, top: TOP },
        { input: brand.image, left: LEFT + BRAND_LOGO + 20, top: TOP + Math.round((BRAND_LOGO - brand.height) / 2) },
    ]

    // From the bottom up: the small line, then the name.
    let top = PICTURE_HEIGHT - LINE_BOTTOM - LINE_SIZE
    layers.push({ input: line.image, left: LEFT, top: top })
    top -= 26
    for (const drawn of [...lines].reverse()) {
        top -= cap_height
        layers.push({ input: drawn.image, left: LEFT, top })
        top -= Math.round(name.size * 0.14)
    }
    return await sharp({ create: { width: PICTURE_WIDTH, height: PICTURE_HEIGHT, channels: 3, background: BACKGROUND } })
        .composite(layers)
        .jpeg({ quality: 84, mozjpeg: true })
        .toBuffer()
}
