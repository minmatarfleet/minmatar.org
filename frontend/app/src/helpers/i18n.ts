import type { ToastMessage } from '@helpers/toast'
import { getLangFromUrl, useTranslations, useTranslatedPath, type TranslationKey } from '@i18n/utils';

export type { TranslationKey };

export function i18n(url:URL) {
    const lang = getLangFromUrl(url);
    const t = useTranslations(lang);
    const translatePath = useTranslatedPath(lang);

    return {
        lang: lang,
        t: t,
        translatePath: translatePath,
    }
}

/** Keys of one family: `KeyFamily<'burst_kind_'>` is every key starting with `burst_kind_`. */
export type KeyFamily<P extends string, S extends string = ''> = Extract<TranslationKey, `${P}${string}${S}`>

/** What `t_key` returns when no key has that prefix and suffix; `t()` rejects it, so the typo fails `astro check`. */
export interface NoTranslationKeyFamily<P extends string, S extends string> {
    no_translation_key_matches: `${P}*${S}`
}

type DynamicPart = string | number | null | undefined

/**
 * A key built from data, e.g. `t(t_key('burst_kind_', kind))` or `t(t_key('', page.slug, '.page_title'))`.
 * The prefix and suffix are checked against ui.ts at compile time; the middle part can only be checked
 * by a test over its values. Same string as the template literal it replaces, so `t()` behaves the same:
 * a missing key still returns undefined.
 */
export function t_key<P extends string, S extends string = ''>(
    prefix: P,
    value: DynamicPart,
    suffix?: S,
): NoInfer<[KeyFamily<P, S>] extends [never] ? NoTranslationKeyFamily<P, S> : KeyFamily<P, S>> {
    return `${prefix}${value}${suffix ?? ''}` as never
}

/**
 * A whole key that comes from data (an API enum, a prop). Nothing about it can be checked at compile
 * time, so prefer `t_key` whenever the key has a fixed prefix or suffix.
 */
export function dynamic_key(key: DynamicPart): TranslationKey {
    return key as TranslationKey
}

/**
 * The translated message for an error code read from the URL (`?error=DENIED`), or null when the code has
 * no translation. Callers render a non-null result with `set:html` and fall back to the code as escaped
 * text: the URL is attacker-controlled, so it must never reach `set:html` itself.
 */
export function query_error_html(t: (key: TranslationKey) => string | undefined, code: string | null): string | null {
    if (!code) return null
    const message = t(dynamic_key(code))
    return typeof message === 'string' && message !== '' ? message : null
}

/** What the page says when adding a character sent the pilot back with `?error=`. A code we have no words for isn't shown. */
export function character_error_toast(t: (key: TranslationKey) => string | undefined, code: string | null): ToastMessage | null {
    if (!code) return null
    const words = query_error_html(t, code)?.replace(/<[^>]*>/g, '')
    return { text: words ?? String(t('account.toast.add_failed')), tone: 'failed' }
}

const plain_error_id = (id: string | null) => id && /^[A-Za-z0-9_-]{1,64}$/.test(id) ? id : null

// Trying again is the whole answer: the pilot said no to Discord, or the sign-in was too old.
const RETRY_ONLY_CODES = ['DENIED', 'LOGIN_STATE']

/**
 * What the sign-in screen says after a failed sign-in. A fault on our side or Discord's also gives the error ID,
 * for support. Nothing else from the link is shown.
 */
export function sign_in_failed_message(
    t: (key: TranslationKey) => string | undefined,
    code: string,
    id: string | null,
): string {
    const failed = String(t('sign_in.failed'))
    const error_id = RETRY_ONLY_CODES.includes(code) ? null : plain_error_id(id)
    return error_id ? `${failed} ${String(t('code_hint')).replace('CODE', error_id)}.` : failed
}

/**
 * The sentence shown after a failed sign-in (`/auth/login?error=CODE&id=ID`). Only a translated message or a
 * plain upper-case code is printed, and the id only when it is a plain token: the link is written by whoever
 * sent it, so nothing else from it is shown.
 */
export function sign_in_error_message(
    t: (key: TranslationKey) => string | undefined,
    error: string,
    id: string | null,
): string {
    const plain_code = /^[A-Z0-9_]{1,40}$/.test(error) ? error : null
    const message = query_error_html(t, error) ?? plain_code ?? t('exchange_token_failed')
    const error_id = plain_error_id(id) ?? '---'
    // Messages that end in a full stop already have one before the hint.
    return `${String(message).replace(/\.$/, '')}. ${String(t('code_hint')).replace('CODE', error_id)}`
}
