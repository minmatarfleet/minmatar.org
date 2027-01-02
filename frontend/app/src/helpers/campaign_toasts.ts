import { type TranslationKey, t_key } from '@helpers/i18n'

const ROLES = ['coordinator', 'fc', 'diplomat', 'recon', 'it'] as const

/** "Runa Sted is a coordinator": what the toast says once someone was given a campaign role. */
export function role_given(t: (key: TranslationKey) => string, kind: string, name: string): string {
    const role = ROLES.find((known) => known === kind)
    return role ? t(t_key('campaigns.toast.is_', role)).replace('{name}', () => name) : ''
}
