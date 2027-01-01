// What an FC typed into the fleet form, kept when the save fails so the
// re-rendered form doesn't lose a long briefing (#3450, FLT-1). Pure, so the
// add and edit pages and the tests share it.

/**
 * Set by the add and edit pages once the API accepted the save; the fleet
 * page it redirects to launches the confetti and deletes it, so a refused
 * save never celebrates.
 */
export const FLEET_SAVED_COOKIE = 'fleet_saved'

/** The API caps a fleet's objective at this many characters. */
export const FLEET_OBJECTIVE_MAX_LENGTH = 200

export interface PostedFleetValues {
    objective:          string;
    description:        string;
    fleet_type:         string | null;
    doctrine_id:        string | null;
    doctrine_variant:   string | null;
    location_id:        string | null;
    audience_id:        string | null;
    campaign_id:        string | null;
    eve_date:           string | null;
    eve_time:           string | null;
    disable_motd:       boolean;
    hide_volunteers:    boolean;
    track_mining:       boolean;
}

interface FormValues {
    get(name:string): FormDataEntryValue | null;
}

function text(data:FormValues, name:string):string | null {
    const value = data.get(name)
    return typeof value === 'string' ? value : null
}

export function posted_fleet_values(data:FormValues):PostedFleetValues {
    return {
        objective: text(data, 'objective') ?? '',
        description: text(data, 'description') ?? '',
        fleet_type: text(data, 'fleet_type'),
        doctrine_id: text(data, 'doctrine_id'),
        doctrine_variant: text(data, 'doctrine_variant'),
        location_id: text(data, 'location_id'),
        audience_id: text(data, 'audience_id'),
        campaign_id: text(data, 'campaign_id'),
        eve_date: text(data, 'eve_date'),
        eve_time: text(data, 'eve_time'),
        disable_motd: data.get('disable_motd') === 'on',
        hide_volunteers: data.get('hide_volunteers') === 'on',
        track_mining: data.get('track_mining') === 'on',
    }
}

/**
 * The form error to show before saving, naming the field, or null. The API
 * would refuse a long objective with a message that doesn't say which field.
 */
export function fleet_form_error(values:Pick<PostedFleetValues, 'objective'>, objective_label:string, too_long:string):string | null {
    if (values.objective.length > FLEET_OBJECTIVE_MAX_LENGTH)
        return `${objective_label}: ${too_long.replace('{max}', String(FLEET_OBJECTIVE_MAX_LENGTH))}`
    return null
}

/**
 * The API's 422 for a long objective ("String should have at most 200
 * characters") names no field; the objective is the only capped one, so
 * the message gets its label.
 */
export function fleet_save_error_message(message:string, objective_label:string):string {
    if (message.includes(`at most ${FLEET_OBJECTIVE_MAX_LENGTH} characters`) && !message.includes(objective_label))
        return `${objective_label}: ${message}`
    return message
}
