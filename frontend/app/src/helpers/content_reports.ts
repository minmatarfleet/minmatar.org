/** The Reports tab of Our content: our campaigns, and every monthly report in one table. */
import { getAllCampaigns } from '@/data/campaigns'
import { formatIsk } from '@/data/campaigns/format'
import { get_issues_sorted as get_market_issues } from '@/data/amamake-market'
import { get_issues_sorted as get_newsletters } from '@/data/newsletter'
import { get_issues_in_zone } from '@/data/warzone'

export const REPORT_KINDS = ['minmatar_amarr', 'gallente_caldari', 'amamake_market', 'newsletter'] as const
export type ReportKind = typeof REPORT_KINDS[number]

export interface MonthlyReport {
    kind:       ReportKind;
    path:       string;
    cover:      string;
    /** What happened, in the report's own words; null for the market, which says its ISK sold. */
    headline:   string | null;
    isk_sold:   string | null;
}

export interface ReportMonth {
    /** "128-11": sorts as text, and is unique. */
    id:         string;
    year:       number;
    /** 1 to 12. */
    month:      number;
    reports:    Partial<Record<ReportKind, MonthlyReport>>;
}

/** The month a report is about, from its slug ("yc128-11"): some are published in the month after. */
export function report_month(slug: string): { year: number, month: number } {
    const match = /yc(\d+)-(\d{2})$/.exec(slug)
    if (!match) throw new Error(`No month in report slug ${slug}`)
    return { year: Number(match[1]), month: Number(match[2]) }
}

/** Newest month first. */
export function report_months(): ReportMonth[] {
    const months = new Map<string, ReportMonth>()
    const add = (slug: string, report: MonthlyReport) => {
        const { year, month } = report_month(slug)
        const id = `${year}-${String(month).padStart(2, '0')}`
        const row = months.get(id) ?? { id, year, month, reports: {} }
        row.reports[report.kind] = report
        months.set(id, row)
    }

    for (const [kind, zone] of [['minmatar_amarr', 'amarr-minmatar'], ['gallente_caldari', 'gallente-caldari']] as const)
        for (const issue of get_issues_in_zone(zone))
            add(issue.slug, { kind, path: issue.permalink_path, cover: issue.cover_image, headline: issue.who_won, isk_sold: null })
    for (const issue of get_market_issues())
        add(issue.slug, { kind: 'amamake_market', path: issue.permalink_path, cover: issue.cover_image, headline: null, isk_sold: formatIsk(issue.sales.isk) })
    for (const issue of get_newsletters())
        add(issue.slug, { kind: 'newsletter', path: issue.permalink_path, cover: issue.cover_image, headline: issue.headline, isk_sold: null })

    return [...months.values()].sort((a, b) => b.year - a.year || b.month - a.month)
}

/** The newest report of a kind, with its month. */
export function latest_report(kind: ReportKind): (MonthlyReport & { month: number, year: number }) | null {
    for (const { month, year, reports } of report_months()) {
        const report = reports[kind]
        if (report) return { ...report, month, year }
    }
    return null
}

export const month_name = (lang: string, month: number): string =>
    new Date(Date.UTC(2000, month - 1, 1)).toLocaleDateString(lang, { month: 'long', timeZone: 'UTC' })

/** Campaigns, newest first: name, ISK destroyed and the year it ended. */
export const campaign_reports = () => getAllCampaigns().map((campaign) => ({
    slug: campaign.slug,
    path: campaign.path,
    cover: campaign.coverImage,
    name_key: campaign.nameKey,
    isk: formatIsk(campaign.iskDestroyed),
    year: campaign.published_at.getUTCFullYear() - 1898,
}))
