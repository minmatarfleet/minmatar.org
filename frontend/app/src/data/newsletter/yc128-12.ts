import type { NewsletterIssue } from './types'

export const SLUG = 'yc128-12'
export const PERMALINK_PATH = `/newsletter/${SLUG}/`
export const COVER_IMAGE = '/images/home-vard-cover-eve.jpg'

const IMG = `/images/newsletter/${SLUG}`
const HELP_URL = 'https://discord.com/channels/1041384161505722368/1183401618943791186'
const QUESTIONS_URL = 'https://discord.com/channels/1041384161505722368/1561471935462903839'
const TOWN_HALL_URL = 'https://youtu.be/OMAijeEnJMA'
/** The declaration cinematic's post, played in the content viewer. */
const DECLARATION_POST = { post_id: 279, slug: 'minmatar-fleet-declares-a-second-holy-war-against-cva', title: 'Minmatar Fleet declares a second holy war against CVA' }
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
    headline: 'We went to war in Providence, and moved fleets to our own voice server',
    dek: 'We went to war in Providence, shuffled the tribes, and moved fleets to our own voice server. Plus 17 chief seats looking for pilots.',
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
            lede: 'We’re at war in Providence! There have been two big nights so far, and thousands of kills. Got a gaming session? Come hang out with us in fleet!',
            figures: [
                {
                    src: `${IMG}/campaign.webp`,
                    width: 1016,
                    height: 536,
                    alt: 'Minmatar Fleet battleships firing in a Providence nebula, from the war declaration cinematic.',
                    caption: 'The war declaration cinematic by Dereekb.',
                    wide: true,
                    post: DECLARATION_POST,
                },
            ],
            cta: {
                links: [
                    { label: 'Open the campaign', href: CAMPAIGN_URL },
                    { label: '5 Dec AAR', href: 'https://www.reddit.com/r/Eve/comments/1ydqa94/aar_amarr_empire_uses_local_pirates_to_gank/', secondary: true },
                    { label: '12 Dec AAR', href: 'https://www.reddit.com/r/Eve/comments/1yjz7gk/aar_outnumbered_21_minmatar_pauses_athanor_with_0/', secondary: true },
                ],
            },
        },
        {
            kind: 'roles',
            id: 'tribes',
            toc_label: 'Tribes',
            kicker: 'Tribes',
            title: 'Tribe shuffling',
            lede: 'We regrouped the tribes and started handing key roles to members across the alliance. That opens a lot of seats, and makes the war machine more coordinated.',
            changes: [
                { title: 'New tribe: Combat', items: ['Dreads → Combat', 'Carriers → Combat', 'Faxes → Combat', 'Fleet Commanders → Combat', 'Fishermen → Combat'] },
                { title: 'New tribe: Support', items: ['Readiness → Support', 'Recon → Support (new)', 'Diplomacy → Support (new)', 'Structures → Support (new)'] },
                { title: 'Pulse', items: ['Fanfest → Pulse'] },
            ],
            seats_title: 'Help wanted',
            seats_lede: 'These tribes are looking for chiefs!',
            tribes: [
                {
                    name: 'Combat',
                    groups: [
                        { group: 'Carriers', href: members_tab(COMBAT, 2), seats: ['USTZ', 'EUTZ'] },
                        { group: 'Dreads', href: members_tab(COMBAT, 1), seats: ['EUTZ'] },
                        { group: 'Fishermen', href: members_tab(COMBAT, 19), seats: ['USTZ'] },
                    ],
                },
                {
                    name: 'Supply',
                    groups: [
                        { group: 'Market', href: members_tab(SUPPLY, 10), seats: ['USTZ', 'EUTZ'] },
                        { group: 'Mining', href: members_tab(SUPPLY, 6), seats: ['USTZ'] },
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
                        { group: 'Diplomacy', href: members_tab(SUPPORT, 22), seats: ['EUTZ'] },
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
            kind: 'features',
            id: 'features',
            toc_label: 'Features',
            kicker: 'Features',
            title: 'New on the site',
            blocks: [
                {
                    kicker: 'Fleets',
                    title: 'Fleets moved to our own Mumble',
                    text: 'Fleet voice is on our own Mumble server now. Your site login is your voice login, with no password, and every fleet gets its own channel.',
                    cta: {
                        links: [
                            { label: 'Set up voice', href: '/voice/' },
                            { label: 'Read the Mumble guide', href: '/learning/guides/mumble-guide/', secondary: true },
                        ],
                    },
                },
                {
                    kicker: 'For FCs',
                    title: 'See enemy capitals before you undock',
                    items: [
                        { title: 'Capital intel', text: 'Where enemy capitals were last seen.' },
                        { title: 'Intel tasks', text: 'Ask Recon scouts to go and look.' },
                        { title: 'D-scan sharing', text: 'Paste a d-scan at /dscan, share the link.' },
                    ],
                    cta: { links: [{ label: 'Open /dscan', href: '/dscan/' }] },
                },
                {
                    kicker: 'Also new',
                    title: 'Small things that save you time',
                    items: [
                        { title: 'New homepage', text: 'What happened this week, on one screen.', href: '/' },
                        { title: 'Universe', text: 'Alliance structures, timers and moons.', href: '/universe/' },
                        { title: 'Mentors', text: 'Book a one-to-one class in the Learning Center.', href: '/learning/mentors/' },
                        { title: 'Tasks', text: 'Everything waiting on you, in one list.', href: '/tasks/' },
                        { title: 'Freight 2.0', text: 'New prices, Express contracts and discount codes.', href: '/market/freight/calculator/' },
                        { title: 'Corp tools', text: 'Bulk member changes, exit surveys and Alumni status.', href: '/alliance/corporations/members/' },
                        { title: 'Invention', text: 'The build planner now does T2 and T3.', href: '/industry/orders/planner/' },
                        { title: 'Faster and safer', text: 'Quicker pages, and every page checked by hand.' },
                    ],
                },
            ],
        },
        {
            kind: 'rollup',
            id: 'fleets',
            toc_label: 'December fleets',
            kicker: 'On grid',
            title: 'December so far',
            stats: [
                { value: '30', label: 'alliance fleets flown' },
                { value: '18', label: 'FCs, 6 of them new' },
                { value: '554', label: 'characters on grid' },
                { value: '71.2B', label: 'ISK destroyed, 40% efficiency' },
            ],
            nights_title: 'Biggest nights',
            nights: [
                { date_label: 'Sat 12 Dec', title: 'Zero seconds in 9-F0B2', fc_name: 'BearThatCares', fc_character_id: 634915984, pilots: 290, isk_destroyed: '43.1B', isk_lost: '67.1B' },
                { date_label: 'Sat 5 Dec', title: 'The mining operation', fc_name: 'BearThatCares', fc_character_id: 634915984, pilots: 237, isk_destroyed: '12.4B', isk_lost: '31.3B' },
            ],
            fcs_title: 'The FCs who took us out',
            fc_groups: [
                {
                    title: 'Strategic fleets',
                    fcs: [
                        { character_id: 634915984, character_name: 'BearThatCares', fleets: 8, first_fleets: false },
                        { character_id: 2121171605, character_name: 'Digital Blink', fleets: 2, first_fleets: true },
                        { character_id: 90146672, character_name: 'Khermes', fleets: 2, first_fleets: false },
                        { character_id: 2123699290, character_name: 'Lilith Himmelsgaenger', fleets: 1, first_fleets: false },
                        { character_id: 2117059479, character_name: 'MiniSpartan', fleets: 1, first_fleets: false },
                    ],
                },
                {
                    title: 'Non-strategic fleets',
                    fcs: [
                        { character_id: 217145210, character_name: 'Darquies Shade', fleets: 2, first_fleets: false },
                        { character_id: 2116401455, character_name: 'AxeI', fleets: 1, first_fleets: false },
                        { character_id: 2115963737, character_name: 'KingEfrainIV Aishai', fleets: 1, first_fleets: true },
                        { character_id: 93788652, character_name: 'Ldbor LaRay', fleets: 1, first_fleets: false },
                        { character_id: 2117059479, character_name: 'MiniSpartan', fleets: 1, first_fleets: false },
                        { character_id: 2120782756, character_name: 'TheRealK0rel', fleets: 1, first_fleets: false },
                        { character_id: 365375372, character_name: 'treges', fleets: 1, first_fleets: false },
                    ],
                },
                {
                    title: 'Supply fleets',
                    fcs: [
                        { character_id: 2124655848, character_name: 'Class-A-Austin', fleets: 2, first_fleets: false },
                        { character_id: 2119021426, character_name: 'Creed Bishop', fleets: 1, first_fleets: false },
                        { character_id: 2122635966, character_name: 'Deryck Munro', fleets: 1, first_fleets: true },
                        { character_id: 2112954532, character_name: "Kel'dar Atram", fleets: 1, first_fleets: false },
                        { character_id: 90118033, character_name: 'Loris Fritz', fleets: 1, first_fleets: true },
                        { character_id: 2117531911, character_name: 'Parv the IV', fleets: 1, first_fleets: true },
                        { character_id: 92977686, character_name: 'Wolf Pappotte', fleets: 1, first_fleets: true },
                    ],
                },
            ],
            welcome: {
                tag: 'Welcome',
                text: 'Digital Blink, Deryck Munro, KingEfrainIV Aishai, Loris Fritz, Parv the IV and Wolf Pappotte ran their first fleets with us this month. o7',
            },
            cta: { links: [{ label: 'Browse past fleets', href: '/fleets/history/' }] },
        },
        {
            kind: 'features',
            id: 'roadmap',
            toc_label: 'Roadmap',
            kicker: 'Roadmap',
            title: 'What we’re building next',
            lede: 'What the site team is working on now, and what comes after it. No dates: each one ships when it’s ready.',
            blocks: [
                {
                    kicker: 'In the works',
                    title: 'Being built now',
                    items: [
                        { title: 'Order a whole fit', text: 'Paste a fit on an industry order and get the ship built fitted.' },
                        { title: 'Volley caller', text: 'Tells artillery fleets when to fire, Split or All per wing.' },
                        { title: 'One path for Discord pings', text: 'Fleets, timers and intel reach every server the same way, allied fleets on #schedule too.' },
                        { title: 'Claude with your own login', text: 'Use the alliance’s Claude tools as yourself, with only what your roles allow.' },
                    ],
                },
                {
                    kicker: 'Up next',
                    title: 'Queued after that',
                    items: [
                        { title: 'Structure fits', text: 'Standard fits for Astrahus, Fortizar, Athanor and the rest in the fittings library.' },
                        { title: 'Militia and no-comms fleets', text: 'Pick militia comms, or no comms, when you schedule a fleet.' },
                        { title: 'Corp Discord invites', text: 'CEOs invite members missing from their corp Discord with one bot message.' },
                        { title: 'Allied timers', text: 'Allies in a campaign post their timers straight to the site.' },
                        { title: 'Truer build costs', text: 'Real refinery taxes, a freight toggle and a Jita profit line in the planner.' },
                        { title: 'SRP on coalition fleets', text: 'Your loss still counts when a coalition FC holds fleet boss.' },
                    ],
                    cta: { links: [{ label: 'Tell us what to build', href: HELP_URL }] },
                },
            ],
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
        thanks: 'BearThatCares',
    },
}
