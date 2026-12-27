import { t_key } from '@helpers/i18n'
import { useTranslations, useTranslatedPath } from '@i18n/utils';

import { record_referral, get_link_stats } from '@helpers/api.minmatar.org/referrals'
import { normalize_share_path, share_page, site_page, site_page_title } from '@helpers/share_pages'
import { guides } from '@/data/guides'

import type { ReferralLinkStats } from '@dtypes/api.minmatar.org'
import type { PageFinderUI, ReferralLinkStatsUI } from '@dtypes/layout_components'

import sitemap from '@json/sitemap.json'
import external_referrals from '@json/external-referrals.json'

/** The public section a page is in: what a page without the share icon is counted as. */
function find_section(pathname:string, lang:'en') {
    const translatePath = useTranslatedPath(lang)
    const address = normalize_share_path(pathname)

    return (sitemap as PageFinderUI[])
        .filter(page => page.publish && (!page.permissions || page.permissions.auth))
        .map(page => ({ page, section: normalize_share_path(translatePath(page.path)) }))
        .filter(({ section }) => address === section || (section.length > 1 && address.startsWith(section)))
        .sort((a, b) => b.section.length - a.section.length)[0]?.page
}

/** What a visit to `pathname` is recorded as: the page itself, or its section. */
export function referral_page(pathname:string, lang:'en'): string | undefined {
    return share_page(pathname)?.page ?? find_section(pathname, lang)?.slug
}

/** Counts a visit through a shared link. One's own visits don't count. */
export async function check_referral_url(current_user_id:number, pathname:string, searchParams:URLSearchParams, clientIP:string, lang:'en') {
    const user_id = parseInt(searchParams.get('ref') ?? '0')

    if (!(user_id > 0) || user_id === current_user_id || !clientIP)
        return

    const page = referral_page(pathname, lang)
    if (!page)
        return

    record_referral(page, user_id, clientIP).catch(err => {
        console.error(err)
    })
}

export async function check_external_referral_url(page_name:string, searchParams:URLSearchParams, clientIP:string, lang:'en') {    
    const referral = external_referrals.find( page => page.name === page_name)
    const user_id = parseInt(searchParams.get('ref') ?? '0')

    if (referral && user_id > 0 && clientIP) {
        record_referral(
            page_name,
            user_id,
            clientIP
        )
        .then(value => {
            console.log('Referral success')
        })
        .catch(err => {
            console.error(err)
        })
    }

    return referral?.target
}

/** Account > Referrals: each shared page by name, the most viewed first. */
export const get_referral_stats = async (access_token:string, lang:'en'): Promise<ReferralLinkStatsUI[]> => {
    const t = useTranslations(lang)
    const translatePath = useTranslatedPath(lang)

    return (await get_link_stats(access_token)).map(stat => referral_row(stat, t, translatePath))
}

function referral_row(
    { name, kind, title, referrals: count }:ReferralLinkStats,
    t:(key:any) => string,
    translatePath:(path:string) => string,
): ReferralLinkStatsUI {
    // The backend knows it: a fit, a fleet. Without a name the pilot can't open it any more.
    if (kind) {
        const type = t(t_key('referrals.kind.', kind))
        return {
            title: title ?? type,
            type: title ? type : undefined,
            count,
            target: name ? translatePath(name) : undefined,
        }
    }

    if (name.startsWith('/')) {
        const page = share_page(name)
        const type = t(t_key('referrals.kind.', page?.kind ?? 'site'))
        const own_title = page?.title(t) ?? guide_title(name)
        return { title: own_title ?? type, type: own_title ? type : undefined, count, target: translatePath(name) }
    }

    // Counts from before pages were recorded one by one.
    const listed = site_page(name)
    if (listed)
        return { title: site_page_title(name, t) ?? name, type: t('referrals.kind.site'), count, target: translatePath(listed.path) }

    const external = external_referrals.find(page => page.name === name)
    if (external)
        return { title: external.title, type: t('referrals.kind.guide'), count, target: external.target }

    return { title: name, type: t('deprecated'), count }
}

const guide_title = (address:string) => guides.find(guide => address === `/learning/guides/${guide.slug}/`)?.title
