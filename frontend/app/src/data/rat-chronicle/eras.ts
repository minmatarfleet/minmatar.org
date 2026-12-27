import type { ChronicleEra } from './types'

/** An era is where the alliance lived. Its chapters are what happened while living there. */
export const rat_chronicle_eras: ChronicleEra[] = [
    {
        id: 'auga',
        name: 'The Auga Era',
        yc: 'YC125',
        line: 'Three regions and the front line of the Amarr war met here. Most nights the war came to the door.',
        sky: '/images/home-auga-cover.jpg',
    },
    {
        id: 'sosala',
        name: 'The Sosala Era',
        yc: 'YC126–127',
        line: 'The heart of Amarr space, until we anchored a Fortizar in it and called it the Watermelon.',
        // An Amarr sky, until there is a screenshot of Sosala.
        sky: '/images/home-amarr-cover.jpg',
    },
    {
        id: 'vard',
        name: 'The Vard Era',
        yc: 'YC127',
        line: 'Six months in the middle of the warzone, most of them at war with the neighbours.',
        sky: '/images/home-vard-cover.jpg',
    },
    {
        id: 'amamake',
        name: 'The Amamake Era',
        yc: 'YC127–128',
        line: 'Home is the Keepstar, and still is. This era is not over.',
        sky: '/images/home-amamake-cover.jpg',
    },
]
