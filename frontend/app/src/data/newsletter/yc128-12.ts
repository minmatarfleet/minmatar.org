import type { NewsletterIssue } from './types'

export const SLUG = 'yc128-12'
export const PERMALINK_PATH = `/newsletter/${SLUG}/`
export const COVER_IMAGE = '/images/home-vard-cover-eve.jpg'

const IMG = `/images/newsletter/${SLUG}`
const HELP_URL = 'https://discord.com/channels/1041384161505722368/1183401618943791186'
const QUESTIONS_URL = 'https://discord.com/channels/1041384161505722368/1561471935462903839'
const TOWN_HALL_URL = 'https://youtu.be/OMAijeEnJMA'
const DECLARATION_URL = 'https://www.youtube.com/watch?v=Ac0J9tuAY-g'
const CAMPAIGN_URL = '/campaigns/second-providence-war/'

const COMBAT = 7
const SUPPLY = 2
const PULSE = 4
const SUPPORT = 8
const members_tab = (tribe_id: number, group_id: number): string => `/alliance/tribes/${tribe_id}/${group_id}/members/`

export const YC128_12: NewsletterIssue = {
    slug: SLUG,
    permalink_path: PERMALINK_PATH,
    published_at: new Date('2026-12-20T00:00:00Z'),
    cover_image: COVER_IMAGE,
    share_image: `${IMG}/share.jpg`,
    eyebrow: "What's new on my.minmatar.org",
    period_label: 'December YC 128',
    dek: 'We went to war in Providence, shuffled the tribes, and moved fleets to our own voice server. Plus 22 chief seats looking for pilots.',
    lead_video: {
        kicker: 'Watch first',
        title: 'The war town hall',
        text: "Why we're going to Providence, what we want out of it, and how to get involved. Worth watching before your first campaign fleet.",
        url: TOWN_HALL_URL,
        thumbnail: `${IMG}/townhall.webp`,
        thumbnail_alt: 'The war town hall, December 2026',
        play_position: 'top-right',
        cta: { links: [{ label: 'Watch on YouTube', href: TOWN_HALL_URL }] },
    },
    sections: [
        {
            kind: 'feature',
            id: 'war',
            layout: 'story',
            toc_label: 'War',
            kicker: 'Campaigns',
            title: 'Second Providence War',
            lede: 'We’re at war in Providence, beside Obsidian Front, Cryonic Origin and CAMELOT. Got an hour? Join whatever fleet is up. Every one counts.',
            panel: {
                title: 'From the front',
                paragraphs: [
                    '<b>5 Dec · The “mining” op.</b> 230 battleships escorted a Rorqual with no mining modules. <a href="https://www.reddit.com/r/Eve/comments/1ydqa94/aar_amarr_empire_uses_local_pirates_to_gank/">AAR</a> · <a href="https://br.evetools.org/br/6b145b3e53036709f52b9209">BR</a>',
                    '<b>12 Dec · Zero seconds.</b> We paused the 9-F0B2 Athanor at zero and killed it. It cost us two capitals. <a href="https://www.reddit.com/r/Eve/comments/1yjz7gk/aar_outnumbered_21_minmatar_pauses_athanor_with_0/">AAR</a> · <a href="https://br.evetools.org/br/6b1db84fad0887097bcb2b6e">BR</a>',
                    'We lost the ISK both nights. We’d fly them again.',
                ],
            },
            figures: [
                {
                    src: `${IMG}/campaign.webp`,
                    width: 1440,
                    height: 760,
                    alt: 'The Second Providence War campaign Overview: destruction, recent structure kills and active pilots for each side.',
                    caption: 'Every kill from the start date, counted the same way for both sides.',
                    wide: true,
                },
            ],
            cta: {
                links: [
                    { label: 'Open the campaign', href: CAMPAIGN_URL },
                    { label: 'Watch the declaration', href: DECLARATION_URL, secondary: true },
                ],
            },
        },
        {
            kind: 'roles',
            id: 'tribes',
            toc_label: 'Tribes',
            kicker: 'Tribes',
            title: 'Tribe shuffling',
            lede: 'We reshaped the tribes so every group has a leader in both timezones. More than half the chief seats are empty. That’s where you come in.',
            items: [
                { title: 'New tribes:', text: 'Combat (Dreads, Carriers, Fleet Commanders, Fishermen) and Support (Readiness, Recon, Diplomacy, Structures).' },
                { title: 'Fanfest', text: 'moved into Pulse.' },
                { title: 'Two chiefs per group:', text: 'one USTZ, one EUTZ.' },
                { title: 'Volunteer', text: 'from a group’s Members tab after 30 days.' },
                { title: 'Chiefs', text: 'now set ranks, requirements and group fleets on the site.' },
            ],
            seats_title: '22 open seats',
            seats_lede: 'Pick a group, open its Members tab, press Volunteer.',
            tribes: [
                {
                    name: 'Combat',
                    groups: [
                        { group: 'Dreads', href: members_tab(COMBAT, 1), seats: ['USTZ', 'EUTZ'] },
                        { group: 'Carriers', href: members_tab(COMBAT, 2), seats: ['USTZ', 'EUTZ'] },
                        { group: 'Fleet Commanders', href: members_tab(COMBAT, 18), seats: ['USTZ', 'EUTZ'] },
                        { group: 'Fishermen', href: members_tab(COMBAT, 19), seats: ['USTZ'] },
                    ],
                },
                {
                    name: 'Supply',
                    groups: [
                        { group: 'Market', href: members_tab(SUPPLY, 10), seats: ['USTZ', 'EUTZ'] },
                        { group: 'Mining', href: members_tab(SUPPLY, 6), seats: ['EUTZ'] },
                        { group: 'Production', href: members_tab(SUPPLY, 5), seats: ['EUTZ'] },
                        { group: 'Planetary Interaction', href: members_tab(SUPPLY, 7), seats: ['USTZ'] },
                        { group: 'Loyalty Points', href: members_tab(SUPPLY, 16), seats: ['USTZ'] },
                    ],
                },
                {
                    name: 'Pulse',
                    groups: [
                        { group: 'Technology', href: members_tab(PULSE, 12), seats: ['EUTZ'] },
                        { group: 'Tournaments', href: members_tab(PULSE, 17), seats: ['EUTZ'] },
                        { group: 'Fanfest', href: members_tab(PULSE, 20), seats: ['EUTZ'] },
                    ],
                },
                {
                    name: 'Support',
                    groups: [
                        { group: 'Structures', href: members_tab(SUPPORT, 23), seats: ['USTZ', 'EUTZ'] },
                        { group: 'Diplomacy', href: members_tab(SUPPORT, 22), seats: ['USTZ', 'EUTZ'] },
                        { group: 'Recon', href: members_tab(SUPPORT, 21), seats: ['USTZ'] },
                        { group: 'Readiness', href: members_tab(SUPPORT, 14), seats: ['EUTZ'] },
                    ],
                },
            ],
            cta: {
                links: [
                    { label: 'Find your tribe', href: '/alliance/tribes/' },
                    { label: 'Ask in #questions', href: QUESTIONS_URL, secondary: true },
                ],
            },
        },
        {
            kind: 'hits',
            id: 'voice',
            toc_label: 'Voice',
            kicker: 'Fleets',
            title: 'Fleets moved to our own Mumble',
            items: [
                { title: '1. Sign in at /voice', text: 'Your site login is your voice login. No password.' },
                { title: '2. Install Mumble', text: 'The page walks you through it.' },
                { title: '3. Join your fleet', text: 'Every fleet has its own channel, plus a listen-only one.' },
            ],
            cta: { links: [{ label: 'Set up voice', href: '/voice/' }] },
        },
        {
            kind: 'feature',
            id: 'intel',
            layout: 'split',
            toc_label: 'Intel',
            kicker: 'For FCs',
            title: 'See enemy capitals before you undock',
            figures: [
                {
                    src: `${IMG}/capital-intel.webp`,
                    width: 1170,
                    height: 700,
                    alt: 'Capital intel: enemy capitals and where they were last seen.',
                    caption: 'The capital list FCs check before a fight.',
                },
            ],
            list: [
                { title: 'Capital intel', text: 'Where enemy capitals were last seen.' },
                { title: 'Intel tasks', text: 'Ask Recon scouts to go and look.' },
                { title: 'D-scan sharing', text: 'Paste a d-scan at /dscan, share the link.' },
            ],
            cta: { links: [{ label: 'Open /dscan', href: '/dscan/' }] },
        },
        {
            kind: 'rollup',
            id: 'fleets',
            toc_label: 'December fleets',
            kicker: 'On grid',
            title: 'December in fleets',
            stats: [
                { value: '00', label: 'alliance fleets flown' },
                { value: '00', label: 'FCs, 0 of them new' },
                { value: '000', label: 'characters on grid' },
                { value: '000B', label: 'ISK destroyed, 00% efficiency' },
            ],
            nights_title: 'Biggest nights',
            nights: [
                { date_label: 'Sat 12 Dec', title: 'Zero seconds in 9-F0B2', fc_name: 'BearThatCares', fc_character_id: 634915984, pilots: 0, isk_destroyed: '000B', isk_lost: '000B' },
                { date_label: 'Sat 5 Dec', title: 'The mining operation', fc_name: 'BearThatCares', fc_character_id: 634915984, pilots: 0, isk_destroyed: '000B', isk_lost: '000B' },
            ],
            fcs_title: 'The FCs who took us out',
            fcs: [{ character_id: 634915984, character_name: 'BearThatCares', fleets: 0, first_fleets: false }],
            welcome: { tag: 'Welcome', text: 'New pilots who flew their first fleet this month go here.' },
            cta: { links: [{ label: 'Browse past fleets', href: '/fleets/history/' }] },
        },
        {
            kind: 'hits',
            id: 'also',
            toc_label: 'More',
            kicker: 'Also new',
            title: 'Small things that save you time',
            items: [
                { title: 'New homepage', text: 'What happened this week, on one screen.' },
                { title: 'Universe', text: 'Alliance structures, timers and moons.' },
                { title: 'Mentors', text: 'Book a one-to-one class in the Learning Center.' },
                { title: 'Tasks', text: 'Everything waiting on you, in one list.' },
                { title: 'Freight 2.0', text: 'New prices, Express contracts and discount codes.' },
                { title: 'Corp tools', text: 'Bulk member changes, exit surveys and Alumni status.' },
                { title: 'Invention', text: 'The build planner now does T2 and T3.' },
                { title: 'Faster and safer', text: 'Quicker pages, and every page checked by hand.' },
            ],
            cta: { links: [{ label: 'Open your account', href: '/account/' }] },
        },
        {
            kind: 'feature',
            id: 'help',
            toc_label: 'Help',
            kicker: 'Tell us',
            title: 'Found a bug? Want something built?',
            lede: 'Open a ticket in #help. New to the game? Ask anything in #questions.',
            cta: {
                links: [
                    { label: 'Open #help', href: HELP_URL },
                    { label: 'Ask in #questions', href: QUESTIONS_URL, secondary: true },
                ],
            },
        },
        {
            kind: 'reading',
            id: 'reading',
            toc_label: 'Reading',
            kicker: 'On the site',
            title: 'Something to read',
            books: [
                { title: 'November Frontline Report', text: 'A month in the Amarr–Minmatar warzone, and 3.7T more ISK destroyed in Amamake.', href: '/warzone/yc128-11/' },
                { title: 'November Economic Report', text: '1.43T ISK traded in Amamake, up 14%.', href: '/amamake-market/yc128-11/' },
                { title: 'Gallente–Caldari Frontline', text: 'November in the other warzone.', href: '/warzone/gallente-caldari-yc128-11/' },
                { title: 'The Rat Chronicle', tag: 'Rebuilt', text: 'Our history in nine chapters, under four eras.', href: '/alliance/story/' },
            ],
        },
    ],
    footer: {
        thanks: 'Built this month by BearThatCares and Beautiful Mim. Thanks to everyone who opened a ticket, tested something half-finished, or told us what was confusing.',
    },
}
