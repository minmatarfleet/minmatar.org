import type { MyDualCitizen } from '@dtypes/api.minmatar.org'
import { account_user_id_query } from '@helpers/account_user_query'
import type { i18n } from '@helpers/i18n'
import { get_app_url, get_public_api_url } from '@helpers/env'

/** The account page asks for a character until one is linked. It counts as one thing to fix. */
export const asks_for_dual_citizen = (dual_citizen: MyDualCitizen | null) =>
    dual_citizen !== null && dual_citizen.flagged && !dual_citizen.linked

/** EVE's login for the dual citizen character, with public scopes only. */
export const dual_citizen_login_url = (auth_token: string | false, account_path: string) =>
    `${get_public_api_url()}/api/eveonline/characters/add?redirect_url=${get_app_url()}${account_path}${account_user_id_query(auth_token)}&dual_citizen=true`

type Translate = ReturnType<typeof i18n>['t']

export type DualCitizenLoginError = 'ours' | 'main' | 'not_checked'

const LOGIN_ERRORS: DualCitizenLoginError[] = ['ours', 'main', 'not_checked']

const LOGIN_OUTCOMES = ['linked', 'off', 'public'] as const

/** Longest name EVE allows, and only what a name can hold: it comes from the address. */
const CHARACTER_NAME = /^[A-Za-z0-9'. -]{1,37}$/

/** What the EVE login answered, as `backend/dual_citizens/login.py` puts it in the address. */
export function dual_citizen_login_answer(params: URLSearchParams) {
    const code = params.get('error')
    const error = code?.startsWith('dual_citizen_')
        ? LOGIN_ERRORS.find((known) => code === `dual_citizen_${known}`) ?? null
        : null
    const name = params.get('character') ?? ''
    const outcome = LOGIN_OUTCOMES.find((known) => known === params.get('dual_citizen')) ?? null
    return {
        error,
        character_name: (error === 'ours' || error === 'main') && CHARACTER_NAME.test(name) ? name : null,
        outcome,
    }
}

/** Why the login wasn't taken, in words. */
export function dual_citizen_login_problem(t: Translate, error: DualCitizenLoginError | null, character_name: string | null) {
    if (!error) return null
    return t(`account.dual_citizen.${error}`).replace('~NAME', character_name ?? t('account.dual_citizen.that_character'))
}
