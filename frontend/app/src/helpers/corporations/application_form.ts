/**
 * Alpine state for a corporation application (the shared form, and the
 * Academy's, which asks three more things): activity period to timezone,
 * Discord length budget, which answers are missing, and the draft kept in
 * the browser. The two differ in a config.
 */
import {
    L3ARN_APPLICATION_ACTIVITY_PERIODS,
    L3ARN_APPLICATION_DESCRIPTION_FIXED_OVERHEAD,
    L3ARN_APPLICATION_DESCRIPTION_MAX_LENGTH,
    L3ARN_APPLICATION_FIELD_LIMITS,
    L3ARN_APPLICATION_HOW_FOUND_OPTIONS,
    L3ARN_APPLICATION_REGIONS,
    L3ARN_APPLICATION_ROLES,
    L3ARN_REGION_PERIOD_TO_TIMEZONE,
} from '@helpers/corporations/l3arn_application';
import {
    CORPORATION_APPLICATION_DESCRIPTION_FIXED_OVERHEAD,
    CORPORATION_APPLICATION_DESCRIPTION_MAX_LENGTH,
    CORPORATION_APPLICATION_FIELD_LIMITS,
} from '@helpers/corporations/corporation_application';
import { application_draft_members } from '@helpers/corporations/application_drafts';

type FieldInitial = "''" | '[]' | 'false';

/** On the answer to a sent application. A session that ended redirects too, and must not drop the draft. */
export const APPLICATION_SENT_HEADER = 'X-Application-Sent'

export interface ApplicationFormConfig {
    fields: ReadonlyArray<readonly [name: string, initial: FieldInitial]>;
    field_limits: Readonly<Record<string, number>>;
    description_max_length: number;
    description_fixed_overhead: number;
    /** Count the listed other corporations against the Discord budget. */
    count_other_corporations: boolean;
    /** Each answer the pilot must give, in page order, with the JS that is truthy once they have. */
    required: ReadonlyArray<readonly [name: string, given: string]>;
}

const quoted_list = (values: readonly string[]) =>
    values.map((value) => `'${value}'`).join(', ');

const filled = (field: string) => `this.${field}.trim()`;

/** Given anew with every application, never carried over from the last one. */
const CONFIRMATIONS = ['agree_tenets', 'confirm_omega', 'confirm_auth_chars'];

/** Filled in for the pilot: on their own they aren't an answer worth keeping. */
const DETECTED = ['activity_region', 'user_timezone', 'timezone'];

/** Alpine `x-data` object source for an application form. */
export function applicationAlpineState(
    config: ApplicationFormConfig,
    viewer: { user_id: number, corporation_id: number },
): string {
    const regionValues = quoted_list(L3ARN_APPLICATION_REGIONS);
    const periodValues = quoted_list(L3ARN_APPLICATION_ACTIVITY_PERIODS);
    const regionPeriodMapping = JSON.stringify(L3ARN_REGION_PERIOD_TO_TIMEZONE);
    const fieldLimits = JSON.stringify(config.field_limits);
    const fields = JSON.stringify(config.fields.map(([name]) => name));
    const stateFields = config.fields
        .map(([name, initial]) => `        ${name}: ${initial},\n`)
        .join('');
    const required = config.required
        .map(([name, given]) => `                ['${name}', ${given}],\n`)
        .join('');
    const corpsLength = config.count_other_corporations
        ? `            const corpsLength = (this.other_corporations || []).join(', ').length || 4;\n`
        : '';
    const corpsTerm = config.count_other_corporations ? ' + corpsLength' : '';

    return `{
${stateFields}        // Send was pressed: what is missing shows from then on.
        tried: false,
        sending: false,
        failed: false,
        // The main's name and alliance from the account, set by the
        // application prefill partial; they fill a disclosure field when its
        // box is ticked and it is still empty (#3225).
        prefill: {},
${application_draft_members(viewer.user_id)}
        detectActivityRegion() {
            try {
                const timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone;
                if (
                    timeZone.startsWith('America/')
                    || timeZone === 'Pacific/Honolulu'
                    || timeZone === 'Pacific/Pago_Pago'
                    || timeZone === 'Pacific/Midway'
                ) {
                    return 'US';
                }
                if (
                    timeZone.startsWith('Asia/')
                    || timeZone.startsWith('Australia/')
                    || (
                        timeZone.startsWith('Pacific/')
                        && timeZone !== 'Pacific/Honolulu'
                        && timeZone !== 'Pacific/Pago_Pago'
                        && timeZone !== 'Pacific/Midway'
                    )
                ) {
                    return 'AP';
                }
                return 'EU';
            } catch (error) {
                const utcOffsetHours = -new Date().getTimezoneOffset() / 60;
                if (utcOffsetHours <= -2) {
                    return 'US';
                }
                if (utcOffsetHours >= 5) {
                    return 'AP';
                }
                return 'EU';
            }
        },
        detectUserTimezone() {
            try {
                return Intl.DateTimeFormat().resolvedOptions().timeZone || '';
            } catch (error) {
                return '';
            }
        },
        syncTimezoneFromActivity() {
            const mapping = ${regionPeriodMapping};
            if (
                [${regionValues}].includes(this.activity_region)
                && [${periodValues}].includes(this.activity_period)
            ) {
                this.timezone = mapping[this.activity_region][this.activity_period];
            } else {
                this.timezone = '';
            }
        },
        fieldWithinLimit(field) {
            const limits = ${fieldLimits};
            return (this[field]?.length ?? 0) <= limits[field];
        },
        descriptionWithinLimit() {
            const limits = ${fieldLimits};
            const userTextLength = Object.keys(limits).reduce(
                (total, field) => total + (this[field]?.length ?? 0),
                0,
            );
${corpsLength}            return (
                ${config.description_fixed_overhead} + userTextLength${corpsTerm}
                <= ${config.description_max_length}
            );
        },
        // The required answers still to give, in page order.
        missing() {
            this.syncTimezoneFromActivity();
            return [
${required}                ['length', this.descriptionWithinLimit()],
            ].filter(([, given]) => !given).map(([name]) => name);
        },
        // names: one question can hold several answers, separated by spaces.
        is_missing(names) {
            const missing = this.tried ? this.missing() : [];
            return names.split(' ').some((name) => missing.includes(name));
        },
        answers() {
            this.syncTimezoneFromActivity();
            return Object.fromEntries(${fields}.map((field) => [field, this[field]]));
        },
        restore(answers, skip = []) {
            const limits = ${fieldLimits};
            for (const field of ${fields}) {
                const value = answers?.[field];
                if (skip.includes(field) || value == null) continue;
                if (typeof value !== typeof this[field] || Array.isArray(value) !== Array.isArray(this[field])) continue;
                this[field] = typeof value === 'string' && limits[field] ? value.slice(0, limits[field]) : value;
            }
        },
        // The draft for this corporation, else the answers last sent to another.
        init() {
            const saved = this.drafts_read();
            const draft = saved.drafts[${viewer.corporation_id}];
            if (draft) this.restore(draft.answers);
            else this.restore(saved.last, ${JSON.stringify(CONFIRMATIONS)});
            this.user_timezone = this.detectUserTimezone() || 'UTC';
            this.activity_region = this.detectActivityRegion();
            this.syncTimezoneFromActivity();
        },
        answer_changed() {
            const answers = this.answers();
            const started = Object.entries(answers).some(([field, value]) =>
                !${JSON.stringify(DETECTED)}.includes(field)
                && (typeof value === 'string' ? value.trim() : Array.isArray(value) ? value.length : value));
            const saved = this.drafts_read();
            if (started) saved.drafts[${viewer.corporation_id}] = { answers, left: this.missing().length };
            else delete saved.drafts[${viewer.corporation_id}];
            this.drafts_write(saved);
        },
        onExistingPlayerAltChange() {
            if (!this.is_existing_player_alt) {
                this.main_character_name = '';
            } else if (!this.main_character_name && this.prefill.main) {
                this.main_character_name = this.prefill.main;
            }
            this.answer_changed();
        },
        onOtherAllianceMemberChange() {
            if (!this.is_other_alliance_member) {
                this.other_alliance_affiliation = '';
            } else if (!this.other_alliance_affiliation && this.prefill.alliance) {
                this.other_alliance_affiliation = this.prefill.alliance;
            }
            this.answer_changed();
        },
        // Sends it, or takes the pilot to the first answer that is missing.
        send(form) {
            this.tried = true;
            this.failed = false;
            const first = this.missing()[0];
            if (first) {
                this.$nextTick(() => {
                    const question = form.querySelector('[data-question~="' + first + '"]');
                    question?.scrollIntoView({ block: 'center' });
                    const inputs = Array.from(question?.querySelectorAll('input:not([type=hidden]), textarea, select') ?? []);
                    (inputs.find((input) => input.dataset.answer === first) ?? inputs[0])?.focus({ preventScroll: true });
                });
                return;
            }
            if (this.sending) return;
            this.sending = true;
            form.dispatchEvent(new CustomEvent('send-application'));
        },
        // The site took it: these answers start the next form, and the draft goes.
        sent() {
            const saved = this.drafts_read();
            saved.last = this.answers();
            delete saved.drafts[${viewer.corporation_id}];
            this.drafts_write(saved);
        },
        // Stays "sending" after a success, while the page changes.
        answered(event) {
            if (event.detail.successful && event.detail.xhr.getResponseHeader('HX-Redirect')) return;
            this.sending = false;
            this.failed = !event.detail.successful;
        },
    }`;
}

const role_given = `this.roles.some((role) => [${quoted_list(L3ARN_APPLICATION_ROLES)}].includes(role))`;
const DISCLOSURE = [
    ['main_character_name', `(!this.is_existing_player_alt || ${filled('main_character_name')})`],
    ['other_alliance_affiliation', `(!this.is_other_alliance_member || ${filled('other_alliance_affiliation')})`],
] as const;
const HOW_FOUND = [
    ['how_found', `[${quoted_list(L3ARN_APPLICATION_HOW_FOUND_OPTIONS)}].includes(this.how_found)`],
    ['how_found_other', `(this.how_found !== 'other' || ${filled('how_found_other')})`],
] as const;

export const CORPORATION_APPLICATION_FORM: ApplicationFormConfig = {
    fields: [
        ['introduction', "''"],
        ['activity_region', "''"],
        ['activity_period', "''"],
        ['timezone', "''"],
        ['user_timezone', "''"],
        ['roles', '[]'],
        ['doctrines', "''"],
        ['how_found', "''"],
        ['how_found_other', "''"],
        ['is_existing_player_alt', 'false'],
        ['is_other_alliance_member', 'false'],
        ['main_character_name', "''"],
        ['other_alliance_affiliation', "''"],
        ['agree_tenets', 'false'],
        ['confirm_auth_chars', 'false'],
    ],
    field_limits: CORPORATION_APPLICATION_FIELD_LIMITS,
    description_max_length: CORPORATION_APPLICATION_DESCRIPTION_MAX_LENGTH,
    description_fixed_overhead: CORPORATION_APPLICATION_DESCRIPTION_FIXED_OVERHEAD,
    count_other_corporations: false,
    // The doctrine comment is optional: readiness comes from the site (#3225).
    required: [
        ['introduction', filled('introduction')],
        ['activity_period', 'this.timezone'],
        ['roles', role_given],
        ...DISCLOSURE,
        ['agree_tenets', 'this.agree_tenets'],
        ['confirm_auth_chars', 'this.confirm_auth_chars'],
        ...HOW_FOUND,
    ],
};

export const L3ARN_APPLICATION_FORM: ApplicationFormConfig = {
    fields: [
        ['introduction', "''"],
        ['activity_region', "''"],
        ['activity_period', "''"],
        ['timezone', "''"],
        ['user_timezone', "''"],
        ['roles', '[]'],
        ['goals', "''"],
        ['how_found', "''"],
        ['how_found_other', "''"],
        ['other_corporations', '[]'],
        ['is_existing_player_alt', 'false'],
        ['is_other_alliance_member', 'false'],
        ['main_character_name', "''"],
        ['other_alliance_affiliation', "''"],
        ['agree_tenets', 'false'],
        ['confirm_omega', 'false'],
        ['confirm_auth_chars', 'false'],
    ],
    field_limits: L3ARN_APPLICATION_FIELD_LIMITS,
    description_max_length: L3ARN_APPLICATION_DESCRIPTION_MAX_LENGTH,
    description_fixed_overhead: L3ARN_APPLICATION_DESCRIPTION_FIXED_OVERHEAD,
    count_other_corporations: true,
    required: [
        ['goals', filled('goals')],
        ['introduction', filled('introduction')],
        ['activity_period', 'this.timezone'],
        ['roles', role_given],
        ...DISCLOSURE,
        ['agree_tenets', 'this.agree_tenets'],
        ['confirm_omega', 'this.confirm_omega'],
        ['confirm_auth_chars', 'this.confirm_auth_chars'],
        ...HOW_FOUND,
    ],
};
