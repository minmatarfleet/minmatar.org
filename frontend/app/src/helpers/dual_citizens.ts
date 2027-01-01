import type { MyDualCitizen } from '@dtypes/api.minmatar.org'
import { account_user_id_query } from '@helpers/account_user_query'
import { get_app_url, get_public_api_url } from '@helpers/env'

/** The account page asks for a character until one is linked. It counts as one thing to fix. */
export const asks_for_dual_citizen = (dual_citizen: MyDualCitizen | null) =>
    dual_citizen !== null && dual_citizen.flagged && !dual_citizen.linked

/** EVE's login for the dual citizen character, with public scopes only. */
export const dual_citizen_login_url = (auth_token: string | false, account_path: string) =>
    `${get_public_api_url()}/api/eveonline/characters/add?redirect_url=${get_app_url()}${account_path}${account_user_id_query(auth_token)}&dual_citizen=true`

export type DualCitizenLoginError = 'ours' | 'not_checked'

/** Longest name EVE allows, and only what a name can hold: it comes from the address. */
const CHARACTER_NAME = /^[A-Za-z0-9'. -]{1,37}$/

/** What the EVE login answered, as `backend/dual_citizens/login.py` puts it in the address. */
export function dual_citizen_login_answer(params: URLSearchParams) {
    const code = params.get('error')
    const error: DualCitizenLoginError | null = code === 'dual_citizen_ours'
        ? 'ours'
        : code === 'dual_citizen_not_checked' ? 'not_checked' : null
    const name = params.get('character') ?? ''
    const outcome = params.get('dual_citizen')
    return {
        error,
        character_name: error === 'ours' && CHARACTER_NAME.test(name) ? name : null,
        outcome: outcome === 'linked' || outcome === 'off' ? outcome : null,
    }
}
