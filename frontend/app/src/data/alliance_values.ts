import { i18n, t_key } from '@helpers/i18n'
import { pageProgressFromSections } from '@helpers/pageProgress'

/**
 * The seven values of Our values, in reading order. The text of each is
 * `alliance.values.<key>.title` and `.line` in ui.ts. The drawings are cropped
 * to stand on the bottom edge of their file; `width` and `height` are the file's.
 */
export const ALLIANCE_VALUES = [
    { key: 'game', section_id: 'we-like-the-game', picture: '/images/sneak/duck.webp', width: 407, height: 448 },
    { key: 'respect', section_id: 'we-respect-everyone', picture: '/images/sneak/values/respect.svg', width: 640, height: 512 },
    { key: 'ourselves', section_id: 'we-support-ourselves', picture: '/images/sneak/values/ourselves.svg', width: 672, height: 512 },
    { key: 'each', section_id: 'we-support-each-other', picture: '/images/sneak/values/each.svg', width: 850, height: 512 },
    { key: 'cool', section_id: 'we-keep-it-cool', picture: '/images/sneak/values/cool.svg', width: 640, height: 512 },
    { key: 'adapt', section_id: 'we-adapt-fast', picture: '/images/sneak/values/adapt.svg', width: 640, height: 512 },
    { key: 'content', section_id: 'we-create-content', picture: '/images/sneak/values/content.svg', width: 660, height: 512 },
] as const

/** The three things under "We don't tolerate": `alliance.values.not_tolerated.<key>`. */
export const NOT_TOLERATED = ['offensive', 'betrayal', 'spoiling'] as const

export const NOT_TOLERATED_SECTION_ID = 'we-dont-tolerate'

/** Reading progress of Our values. Changing the words asks for a new read. */
export function alliance_values_progress(t: ReturnType<typeof i18n>['t']) {
    return pageProgressFromSections({
        page_key: 'alliance/values',
        page_title: t('alliance.values.page_title'),
        sections: [...ALLIANCE_VALUES.map((value) => value.section_id), NOT_TOLERATED_SECTION_ID],
        version_source: JSON.stringify([
            ...ALLIANCE_VALUES.flatMap(({ key }) => [t(t_key('alliance.values.', key, '.title')), t(t_key('alliance.values.', key, '.line'))]),
            ...NOT_TOLERATED.map((key) => t(t_key('alliance.values.not_tolerated.', key))),
        ]),
    })
}
