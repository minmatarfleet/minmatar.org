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
            lede: 'On 29 November, Minmatar Fleet, Obsidian Front, Cryonic Origin and CAMELOT declared war on Providence. The campaign page counts every kill from the official start date, by the same rules for both sides.',
            panel: {
                title: 'From the front',
                paragraphs: [
                    '<b>The “mining” operation, 5 December.</b> 230 battleships escorted a Rorqual into G-5EN2. It carried 270 combat drones and no mining modules. CVA and Escalate’s capitals ended the operation, but the brawl went on. <a href="https://www.reddit.com/r/Eve/comments/1ydqa94/aar_amarr_empire_uses_local_pirates_to_gank/">Read the AAR</a> · <a href="https://br.evetools.org/br/6b145b3e53036709f52b9209">Battle report</a>',
                    '<b>Zero seconds, 12 December.</b> We killed the G-5EN2 skyhook, got strung out by 100 Abaddons, then paused the 9-F0B2 Athanor with the timer at zero and killed it. It cost us two capitals. <a href="https://www.reddit.com/r/Eve/comments/1yjz7gk/aar_outnumbered_21_minmatar_pauses_athanor_with_0/">Read the AAR</a> · <a href="https://br.evetools.org/br/6b1db84fad0887097bcb2b6e">Battle report</a>',
                    'We lost the ISK on both nights, and we’d fly them again. Between them, small gangs and black ops drops go out every day.',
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
            list: [
                { title: 'Overview.', text: 'Kills, structures and pilots for each side.' },
                { title: 'Battles.', text: 'Every fight, with its own battle report.' },
                { title: 'Deployment bar.', text: 'Shows on every page while we’re deployed.' },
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
            seats_title: 'Open positions',
            seats_lede: '22 seats across 16 groups. Pick one to volunteer.',
            tribes: [
                {
                    name: 'Combat',
                    groups: [
                        { group: 'Dreads', href: members_tab(COMBAT, 1), seats: ['USTZ', 'EUTZ'], members: 70, text: 'Siege green. Our hard answer to anything the enemy puts on field.' },
                        { group: 'Carriers', href: members_tab(COMBAT, 2), seats: ['USTZ', 'EUTZ'], members: 43, text: 'Moves the fleet’s ships across the map.' },
                        { group: 'Fleet Commanders', href: members_tab(COMBAT, 18), seats: ['USTZ', 'EUTZ'], members: 13, text: 'FC development, fleet coverage and commander recognition.' },
                        { group: 'Fishermen', href: members_tab(COMBAT, 19), seats: ['USTZ'], members: 53, text: 'Black ops hunting for capitals and bigger.' },
                    ],
                },
                {
                    name: 'Supply',
                    groups: [
                        { group: 'Market', href: members_tab(SUPPLY, 10), seats: ['USTZ', 'EUTZ'], members: 40, text: 'Doctrine fits and key assets on contract.' },
                        { group: 'Mining', href: members_tab(SUPPLY, 6), seats: ['EUTZ'], members: 92, text: 'Raw materials for every production chain.' },
                        { group: 'Production', href: members_tab(SUPPLY, 5), seats: ['EUTZ'], members: 55, text: 'Builds the subcaps we undock and the capitals that decide fights.' },
                        { group: 'Planetary Interaction', href: members_tab(SUPPLY, 7), seats: ['USTZ'], members: 63, text: 'A steady stream of materials for alliance logistics.' },
                        { group: 'Loyalty Points', href: members_tab(SUPPLY, 16), seats: ['USTZ'], members: 9, text: 'Turns warzone activity into ISK and gear for pilots.' },
                    ],
                },
                {
                    name: 'Pulse',
                    groups: [
                        { group: 'Technology', href: members_tab(PULSE, 12), seats: ['EUTZ'], members: 8, text: 'Builds and runs the site, the bots and the tools.' },
                        { group: 'Tournaments', href: members_tab(PULSE, 17), seats: ['EUTZ'], members: 23, text: 'Represents the alliance in structured competitive play.' },
                        { group: 'Fanfest', href: members_tab(PULSE, 20), seats: ['EUTZ'], members: 8, text: 'Plans the trip to EVE Fanfest together.' },
                    ],
                },
                {
                    name: 'Support',
                    groups: [
                        { group: 'Structures', href: members_tab(SUPPORT, 23), seats: ['USTZ', 'EUTZ'], members: 1, text: 'Keeps citadels, refineries and engineering complexes fuelled and on time for timers.' },
                        { group: 'Diplomacy', href: members_tab(SUPPORT, 22), seats: ['USTZ', 'EUTZ'], members: 1, text: 'Standings, agreements and our voice at the table.' },
                        { group: 'Recon', href: members_tab(SUPPORT, 21), seats: ['USTZ'], members: 2, text: 'Scouts ahead, answers FC intel tasks, tracks enemy capitals.' },
                        { group: 'Readiness', href: members_tab(SUPPORT, 14), seats: ['EUTZ'], members: 8, text: 'Every pilot trained, fitted and ready at fleet time.' },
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
            kind: 'feature',
            id: 'voice',
            layout: 'split',
            toc_label: 'Voice',
            kicker: 'Fleets',
            title: 'Our own voice server',
            lede: 'Fleets now run on our own Mumble. Sign in once at /voice and you’re set.',
            figures: [
                {
                    src: `${IMG}/voice.webp`,
                    width: 640,
                    height: 720,
                    alt: 'The Voice page partway through its setup steps.',
                    caption: 'Install, connect, done. The page waits for you at each step.',
                },
            ],
            list: [
                { title: 'Step by step.', text: 'The Voice page walks you through it.' },
                { title: 'A channel per fleet.', text: 'Plus a listen-only Quiet channel.' },
                { title: 'No password.', text: 'Your site login is your voice login.' },
            ],
            cta: { links: [{ label: 'Set up voice', href: '/voice/' }] },
        },
        {
            kind: 'hits',
            id: 'intel',
            toc_label: 'Intel',
            kicker: 'For FCs',
            title: 'Know what’s coming before you undock',
            figures: [
                {
                    src: `${IMG}/capital-intel.webp`,
                    width: 1170,
                    height: 700,
                    alt: 'Capital intel: enemy capitals and where they were last seen.',
                    caption: 'The capital list FCs check before a fight.',
                },
            ],
            items: [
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
            title: 'Also new on the site',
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
            lede: 'Open a ticket in #help on the alliance Discord. Several fixes in this issue started as your tickets. New to the game? There are no stupid questions in #questions.',
            cta: {
                links: [
                    { label: 'Open #help', href: HELP_URL },
                    { label: 'Ask in #questions', href: QUESTIONS_URL, secondary: true },
                ],
                note: "Say what happened or what you'd like, and add a screenshot if you can.",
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
