/**
 * Sneak poses for whole-page empty states (`EmptyState`'s `picture` slot).
 * The files are cropped to the drawing, so Sneak starts at the page margin,
 * and are all twice the displayed height. The value is the displayed width.
 */
const POSE_WIDTHS = {
    basket: 148,
    box: 216,
    camera: 146,
    capacitor: 156,
    clipboard: 144,
    clock: 146,
    coffee: 147,
    coins: 210,
    duck: 204,
    flag: 224,
    grass: 192,
    lens: 144,
    pencil: 143,
    wrench: 145,
} as const

const POSE_HEIGHT = 224

export type SneakPose = keyof typeof POSE_WIDTHS

/** The `<img>` attributes for a pose: `<img slot="picture" {...sneak_picture('clock')} />`. */
export const sneak_picture = (pose: SneakPose) => ({
    src: `/images/sneak/${pose}.webp`,
    alt: '',
    width: POSE_WIDTHS[pose],
    height: POSE_HEIGHT,
})
