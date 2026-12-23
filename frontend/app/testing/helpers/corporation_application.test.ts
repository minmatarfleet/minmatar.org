import { expect, test } from 'vitest';

import {
    formatCorporationApplicationDoctrines,
    areCorporationApplicationFieldsWithinLimits,
    CORPORATION_APPLICATION_DESCRIPTION_FIXED_OVERHEAD,
    CORPORATION_APPLICATION_DESCRIPTION_MAX_LENGTH,
    CORPORATION_APPLICATION_FIELD_LIMITS,
    CORPORATION_APPLICATION_FORM_PREFIX,
    corporationAnswersFromFormData,
    descriptionFromCorporationFormData,
    formatCorporationApplicationDescription,
    formatCorporationApplicationRequirements,
    formatCorporationApplicationWebDescription,
    isCorporationApplicationComplete,
    isCorporationApplicationDescriptionWithinLimit,
    isL3arnCorporation,
} from '@helpers/corporations/corporation_application';

const completeAnswers = {
    introduction: 'I want to fly with your fleets.',
    activity_region: 'US',
    activity_period: 'evening',
    timezone: 'US',
    user_timezone: 'America/New_York',
    roles: ['fleet_damage', 'fleet_logistics'],
    doctrines: 'CFI, Stabber Fleet Issue, Scythe',
    how_found: 'reddit_post_seen',
    how_found_other: '',
    is_existing_player_alt: false,
    is_other_alliance_member: false,
    main_character_name: '',
    other_alliance_affiliation: '',
    agree_tenets: true,
    confirm_auth_chars: true,
};

test('isL3arnCorporation is false for regular alliance corps', () => {
    expect(isL3arnCorporation({ corporation_name: 'Rattini Tribe' })).toBe(
        false,
    );
});

test('isCorporationApplicationComplete requires shared fields without omega', () => {
    expect(isCorporationApplicationComplete(completeAnswers)).toBe(true);
    // The doctrine comment is optional: readiness comes from the site (#3225).
    expect(
        isCorporationApplicationComplete({
            ...completeAnswers,
            doctrines: '',
        }),
    ).toBe(true);
    expect(
        isCorporationApplicationComplete({
            ...completeAnswers,
            agree_tenets: false,
        }),
    ).toBe(false);
});

test('formatCorporationApplicationWebDescription includes how_found and doctrines', () => {
    const web = formatCorporationApplicationWebDescription(completeAnswers);
    expect(web).toContain('Doctrine ships ready: none yet');
    expect(web).toContain('About doctrines: CFI, Stabber Fleet Issue, Scythe');
    expect(web).toContain('How I found you:');
    expect(web).not.toContain('Omega status');
});

test('formatCorporationApplicationDescription omits how_found for Discord', () => {
    const discord = formatCorporationApplicationDescription(completeAnswers);
    expect(discord).toContain('Doctrine ships ready:');
    expect(discord).not.toContain('How I found you:');
    expect(discord).not.toContain('Omega status');
});

test('formatCorporationApplicationRequirements excludes omega', () => {
    expect(
        formatCorporationApplicationRequirements({
            agree_tenets: true,
            confirm_auth_chars: true,
        }),
    ).toEqual([
        '- ✅ All characters added to website (including ones not joining)',
        '- ✅ Agree to alliance values',
    ]);
});

test('fixed overhead estimate covers Discord description length', () => {
    const emptyLimited = {
        introduction: '',
        doctrines: '',
        how_found_other: '',
        main_character_name: '',
        other_alliance_affiliation: '',
    };
    const answers = {
        ...completeAnswers,
        ...emptyLimited,
        doctrine_readiness: 'x'.repeat(500),
        roles: ['fleet_damage'],
    };
    const actual = formatCorporationApplicationDescription(answers).length;

    expect(CORPORATION_APPLICATION_DESCRIPTION_FIXED_OVERHEAD).toBeGreaterThanOrEqual(
        actual,
    );
});

test('isCorporationApplicationDescriptionWithinLimit respects Discord max', () => {
    expect(isCorporationApplicationDescriptionWithinLimit(completeAnswers)).toBe(
        true,
    );
    expect(
        CORPORATION_APPLICATION_DESCRIPTION_MAX_LENGTH,
    ).toBeLessThanOrEqual(1700);
});

test('areCorporationApplicationFieldsWithinLimits enforces per-field caps', () => {
    expect(areCorporationApplicationFieldsWithinLimits(completeAnswers)).toBe(
        true,
    );
    expect(
        areCorporationApplicationFieldsWithinLimits({
            ...completeAnswers,
            doctrines: 'x'.repeat(
                CORPORATION_APPLICATION_FIELD_LIMITS.doctrines + 1,
            ),
        }),
    ).toBe(false);
});

const PREFIX = CORPORATION_APPLICATION_FORM_PREFIX;

function posted(extra: Record<string, string> = {}): FormData {
    const data = new FormData();
    for (const field of ['introduction', 'activity_region', 'activity_period', 'timezone', 'user_timezone', 'doctrines', 'how_found'] as const) {
        data.set(`${PREFIX}${field}`, completeAnswers[field]);
    }
    for (const role of completeAnswers.roles) {
        data.append(`${PREFIX}roles`, role);
    }
    data.set(`${PREFIX}agree_tenets`, 'on');
    data.set(`${PREFIX}confirm_auth_chars`, 'on');
    for (const [field, value] of Object.entries(extra)) {
        data.set(`${PREFIX}${field}`, value);
    }
    return data;
}

test('descriptionFromCorporationFormData reads corp_app_ fields', () => {
    expect(corporationAnswersFromFormData(posted()).doctrines).toBe(completeAnswers.doctrines);
    const description = descriptionFromCorporationFormData(posted());
    expect(description).toContain(completeAnswers.introduction);
    expect(description).toContain('Doctrine ships ready: none yet');
    expect(description).toContain('How I found you:');
});

test('readiness that could not be read says not available, not none yet', () => {
    const lines = formatCorporationApplicationDoctrines({ doctrines: '', doctrine_readiness: null });
    expect(lines[0]).toBe('- Doctrine ships ready: not available');
    expect(formatCorporationApplicationDoctrines({ doctrines: '', doctrine_readiness: '' })[0])
        .toBe('- Doctrine ships ready: none yet');
});

test('the timezone comes from the activity period, whatever was posted', () => {
    expect(corporationAnswersFromFormData(posted({ timezone: '' })).timezone).toBe('US');
});

test('the server-supplied readiness goes in the description, the comment only when given', () => {
    const description = descriptionFromCorporationFormData(posted({ doctrines: '' }), 'Hurricane (3), Ferox (1)');
    expect(description).toContain('- Doctrine ships ready: Hurricane (3), Ferox (1)');
    expect(description).not.toContain('About doctrines');
});

test('a client cannot supply its own readiness', () => {
    expect(corporationAnswersFromFormData(posted({ doctrine_readiness: 'Titan (99)' })).doctrine_readiness).toBeUndefined();
});
