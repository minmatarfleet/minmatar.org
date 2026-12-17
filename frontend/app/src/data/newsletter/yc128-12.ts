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
    dek: 'This month we went to war in Providence. The tribes got a new shape with 22 chief seats to fill, fleets moved to our own Mumble, and the site picked up a new homepage, a Universe section and intel tools for FCs.',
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
            kicker: 'The Second Providence War',
            title: 'We went to war',
            lede: 'On 29 November, Minmatar Fleet, Obsidian Front, Cryonic Origin and CAMELOT declared war on Providence. The campaign page counts every kill from the official start date, by the same rules for both sides.',
            panel: {
                title: 'From the front',
                paragraphs: [
                    '<b>The mining operation, 5 December.</b> 230 battleships escorted a Rorqual into G-5EN2. It carried 270 combat drones and no mining modules. CVA and Escalate’s capitals ended the operation, but the brawl went on. <a href="https://www.reddit.com/r/Eve/comments/1ydqa94/aar_amarr_empire_uses_local_pirates_to_gank/">Read the AAR</a> · <a href="https://br.evetools.org/br/6b145b3e53036709f52b9209">Battle report</a>',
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
                { title: 'Overview.', text: 'Destruction, structure kills and active pilots for each side, with a note on how each number is counted.' },
                { title: 'Battles.', text: 'Our fights and third-party fights, each with its own battle report and named sides.' },
                { title: 'Activity.', text: 'Every kill and structure, with filters.' },
                { title: 'Deployment bar.', text: 'A strip at the foot of every page while we’re deployed, linked to the campaign.' },
                { title: 'Battle reports at /brs.', text: 'Build one from systems, links or killmails.' },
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
            title: 'Four tribes, and 22 seats to fill',
            lede: 'In December the tribes were reorganised into four: Combat, Supply, Pulse and Support. Every group now has two chief seats, one for USTZ and one for EUTZ, so a chief only leads in their own evening.',
            items: [
                { title: 'Combat, a new tribe', text: 'Dreads, Carriers, Fleet Commanders and Fishermen in one place.' },
                { title: 'Support, a new tribe', text: 'Readiness, plus three new groups: Recon, Diplomacy and Structures.' },
                { title: 'Pulse', text: 'Technology, Thinkspeak, Tournaments, and now Fanfest.' },
                { title: 'Two chiefs per group', text: 'A USTZ seat and an EUTZ seat. Both chiefs lead the group and both get its pings.' },
                { title: 'Volunteer for a seat', text: 'Been in a group for 30 days? Press Volunteer on its Members tab. The alliance executor picks from the offers, and a tribe chief can also seat a member directly.' },
                { title: 'Chiefs tab', text: 'Ranks, requirements, a second Discord server, and a switch for fleets and events.' },
                { title: 'Group fleets', text: 'A daily roundup of group fleets, passed on to approved corp Discords, and quiet pre-pings.' },
                { title: 'Tribes on the site', text: 'Tribes and groups can now be created, renamed, archived and moved between tribes without a developer.' },
            ],
            seats_title: 'Open seats',
            seats_lede: '22 seats are open across 16 groups. Pick a group to see its Members tab, where you volunteer.',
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
            callout: {
                tag: 'Also wanted',
                text: 'FCs of any experience (the Fleet Commanders group teaches), mentors for one-to-one classes, and Recon scouts for the new intel tasks.',
            },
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
            lede: 'Fleets now run on the alliance’s own Mumble. Sign in once at /voice and the site sets you up. There’s no password to remember.',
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
                { title: 'One step at a time.', text: 'The Voice page walks you through installing Mumble and connecting.' },
                { title: 'A channel per fleet.', text: 'Every fleet gets its own channels, including a listen-only Quiet channel.' },
                { title: 'Your ticker on your name.', text: 'Mumble shows your alliance ticker, or your corp’s.' },
                { title: 'A guide for pilots and FCs.', text: 'The Mumble Guide covers channels, Command and push-to-talk.' },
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
                {
                    src: `${IMG}/intel-task.webp`,
                    width: 640,
                    height: 700,
                    alt: 'An intel task with a Recon scout’s answer.',
                    caption: 'Ask Recon to go and look.',
                },
            ],
            items: [
                { title: 'Capital intel', text: 'Where enemy capitals were last seen, for fleet commanders.' },
                { title: 'Intel tasks', text: 'An FC posts a scouting request and Recon scouts pick it up.' },
                { title: 'D-scan sharing', text: 'Paste a d-scan or Local at /dscan and share the link.' },
                { title: 'Mining fleets count', text: 'The AAR shows what each pilot mined.' },
                { title: 'Allied FCs', text: 'FCs from allied alliances can schedule fleets for the campaign.' },
            ],
            cta: { links: [{ label: 'Open /dscan', href: '/dscan/' }] },
        },
        {
            kind: 'feature',
            id: 'home',
            layout: 'split-reverse',
            toc_label: 'Home',
            kicker: 'my.minmatar.org',
            title: 'The front page, rebuilt',
            lede: 'The homepage now shows what’s happening this week: live kills, fleets, industry and the reports worth reading.',
            figures: [
                {
                    src: `${IMG}/home.webp`,
                    width: 1170,
                    height: 760,
                    alt: 'The new homepage: the live band and the week table.',
                    caption: 'What happened this week, on one screen.',
                },
            ],
            list: [
                { title: 'Live band.', text: 'Kills and fleets as they happen.' },
                { title: 'This week.', text: 'Fleet activity and finished industry jobs in one table.' },
                { title: 'Read without leaving.', text: 'Reports, newsletters and story open in place.' },
            ],
            cta: { links: [{ label: 'Open the homepage', href: '/' }] },
        },
        {
            kind: 'feature',
            id: 'universe',
            layout: 'wide',
            toc_label: 'Universe',
            kicker: 'Universe',
            title: 'Structures, timers and moons',
            lede: 'A new Universe section maps alliance structures, timers and moons. To report a structure, paste its Selected Item window.',
            figures: [
                {
                    src: `${IMG}/universe.webp`,
                    width: 1440,
                    height: 760,
                    alt: 'The structure browser with a structure’s fitting and services open.',
                    caption: 'Every alliance structure, with what it’s fitted for.',
                },
            ],
            list: [
                { title: 'Structures.', text: 'Fittings, services, costs and rig tiers.' },
                { title: 'Timers.', text: 'Add one in a few steps. Campaign Discords can report them too.' },
                { title: 'Moons.', text: 'Monthly value, Metenox drills and kill history.' },
            ],
            cta: { links: [{ label: 'Open Universe', href: '/universe/' }] },
        },
        {
            kind: 'hits',
            id: 'learning',
            toc_label: 'Learning',
            kicker: 'Learning Center',
            title: 'Learn from a person, not a wiki',
            items: [
                { title: 'Mentors', text: 'Book a one-to-one class and add it to your calendar.' },
                { title: 'Fleet roles', text: 'Six role guides for your first fleets.' },
                { title: 'ISK Generation', text: 'Guides, and a live reactions tracker.' },
            ],
            cta: {
                links: [
                    { label: 'Find a mentor', href: '/learning/mentors/' },
                    { label: 'Fleet roles', href: '/learning/', secondary: true },
                ],
            },
        },
        {
            kind: 'hits',
            id: 'corps',
            toc_label: 'Corps',
            kicker: 'Corporations',
            title: 'Run your corp from the site',
            items: [
                { title: 'CEO tools', text: 'Promote, put on leave or restore many members at once, and refresh the corp from ESI.' },
                { title: 'Recruiting', text: 'Requirements checked against each applicant, applicant activity for recruiters, a reason recorded for every denial, and stalled applications nudged in Discord.' },
                { title: 'Leaving well', text: 'An exit flow with an exit survey, and an Alumni status for pilots who move on.' },
                { title: 'Academy', text: 'A Graduation tab with six-month reviews.' },
            ],
            cta: { links: [{ label: 'Browse corporations', href: '/alliance/corporations/' }] },
        },
        {
            kind: 'hits',
            id: 'tasks',
            toc_label: 'Tasks',
            kicker: 'Your account',
            title: 'What’s waiting on you',
            callout: {
                tag: 'New',
                text: 'The Tasks page lists everything waiting on you, from applications to review to ESI that needs a refresh. Tasks close themselves when the work is done.',
            },
            items: [
                { title: 'On Discord', text: 'A weekly list, one reminder per task, and quiet hours.' },
                { title: 'Was this helpful?', text: 'Discord notifications now ask, so we can cut the ones that aren’t.' },
            ],
            cta: { links: [{ label: 'See your tasks', href: '/tasks/' }] },
        },
        {
            kind: 'hits',
            id: 'supply',
            toc_label: 'Supply',
            kicker: 'Freight & industry',
            title: 'Hauling and building, priced fairly',
            items: [
                { title: 'Freight pricing 2.0', text: 'New prices, Express contracts, preset alliance stations and discount codes. Contracts show whether the reward matches the quote.' },
                { title: 'Invention', text: 'The build planner now handles T2 and T3, with a build-or-buy saving for each step.' },
                { title: 'Real structure costs', text: 'The planner prices jobs with the structures and rigs we actually have.' },
                { title: 'Fitting orders', text: 'Paste an EFT fit or a wallet export.' },
                { title: 'Buyback', text: 'Ice on the allowlist, more stations, and one LP sell order at a time.' },
            ],
            cta: { links: [{ label: 'Get a freight quote', href: '/market/freight/calculator/' }] },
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
            title: "Smaller things you'll notice",
            items: [
                { title: 'Pick your Discord name', text: 'Choose which character is your nickname.' },
                { title: 'Needs refresh', text: 'Outdated characters say so and refresh in one click.' },
                { title: 'Answer invites from your phone', text: 'No login needed.' },
                { title: 'Trial and leave', text: 'Leave pauses your trial clock, and you get told when you’re promoted.' },
                { title: 'SRP', text: 'Lists the fleet you were in first.' },
                { title: 'Report more structures', text: 'Faction Fortizars, the Palatine Keepstar, cyno beacons and jammers, and Metenox drills from the moons tab.' },
                { title: 'Faster pages', text: 'Pages and the API load quicker, and repeat clicks no longer restart a slow load.' },
                { title: 'Every page checked', text: 'A December crawl of the whole site fixed broken layouts, buttons and wording, page by page.' },
                { title: 'Safer', text: 'What pilots type is cleaned before it reaches a page, a ping or a link.' },
                { title: 'Desktop app 0.13', text: 'Bug fixes and smoother controls everywhere.' },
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
