// The rule for a cover, shown on Foundations › Covers and checked by
// testing/conventions/covers.test.ts. Plain data, so story files can import it.
// Why it is this: docs/design/guide-covers/README.md.

/** Most a cover may measure, each from 0 to 1. */
export const COVER_LIMITS = {
    /** Mean of saturation times value. */
    color:          0.30,
    /** Mean value. */
    brightness:     0.48,
    /** Mean color, counting only hues outside SKY_HUES. */
    outside_skies:  0.03,
}

export type CoverMeasure = Record<keyof typeof COVER_LIMITS, number>

/** The hues of the three skies, in degrees: rust and amber, then night blue. */
const SKY_HUES = [[340, 415], [185, 240]]

const in_a_sky = (hue: number) => SKY_HUES.some(([from, to]) => (hue >= from && hue <= to) || (hue + 360 >= from && hue + 360 <= to))

/** Measures a picture from its raw RGB pixels, `channels` bytes each. */
export function measure_cover(pixels: Uint8Array, channels = 3): CoverMeasure {
    let color = 0
    let brightness = 0
    let outside_skies = 0
    for (let i = 0; i < pixels.length; i += channels) {
        const [r, g, b] = [pixels[i] / 255, pixels[i + 1] / 255, pixels[i + 2] / 255]
        const value = Math.max(r, g, b)
        const strength = value - Math.min(r, g, b) // saturation times value
        brightness += value
        color += strength
        if (strength === 0) continue
        const sixth = value === r ? ((g - b) / strength + 6) % 6 : value === g ? (b - r) / strength + 2 : (r - g) / strength + 4
        if (!in_a_sky(sixth * 60)) outside_skies += strength
    }
    const count = pixels.length / channels
    return { color: color / count, brightness: brightness / count, outside_skies: outside_skies / count }
}

const NAMES: Record<keyof CoverMeasure, string> = {
    color:          'color strength',
    brightness:     'brightness',
    outside_skies:  'color outside the three skies',
}

const percent = (share: number) => `${(share * 100).toFixed(1)}%`

/** What a cover measures too much of, in words; empty when it passes. */
export const cover_problems = (measure: CoverMeasure): string[] =>
    (Object.keys(COVER_LIMITS) as (keyof CoverMeasure)[])
        .filter((key) => measure[key] > COVER_LIMITS[key])
        .map((key) => `${NAMES[key]} ${percent(measure[key])}, at most ${percent(COVER_LIMITS[key])}`)

export const COVER_SKIES = [
    { name: 'Rust', sky: '/images/fitting-cover.jpg', covers: ['/images/readiness-cover.jpg', '/images/warzone-cover.jpg', '/images/blackops-cover.jpg'] },
    { name: 'Amber', sky: '/images/character-info-amarr-cover.jpg', covers: ['/images/timers-cover.jpg', '/images/carriers-cover.jpg', '/images/supply-cover.jpg'] },
    { name: 'Night blue', sky: '/images/character-info-caldari-cover.jpg', covers: ['/images/market-cover.jpg', '/images/guides-cover.jpg', '/images/assets-cover.jpg'] },
]

// The two drawn for this page are in rust/public/covers. Relative, so they resolve under /rust/ in production.
export const COVER_EXAMPLES = [
    { title: 'Keep the sky', line: 'A new color for each guide breaks the set.', wrong: 'covers/dont-new-sky.webp', right: '/images/guides/tiles/navy-frigate-guide.webp' },
    { title: 'Keep it dark', line: 'The title sits on top, so bright pictures fight it.', wrong: 'covers/dont-bright.webp', right: '/images/guides/tiles/onboarding-home-base.webp' },
    { title: 'One subject', line: 'Screenshots and small text blur at this size.', wrong: '/images/guides/faction-warfare-basics-map.png', right: '/images/guides/tiles/faction-warfare-basics.webp' },
]

/** Medians when the rule was written, 2026-12-27. */
export const COVER_TYPICAL = [
    { name: 'Strength of color', limit: COVER_LIMITS.color, mim: '14%', bright: '19%', now: '11%' },
    { name: 'Brightness', limit: COVER_LIMITS.brightness, mim: '27%', bright: '37%', now: '24%' },
    { name: 'Color outside the three skies', limit: COVER_LIMITS.outside_skies, mim: 'under 1%', bright: 'up to 25%', now: 'under 1%' },
    { name: 'Covers that fail', limit: null, mim: '13 of 85', bright: '18 of 49', now: '0 of 48' },
]
