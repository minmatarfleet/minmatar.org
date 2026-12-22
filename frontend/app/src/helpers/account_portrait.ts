import { get_player_icon } from '@helpers/eve_image'

interface AstroCookies {
    has(name: string): boolean;
    get(name: string): { value: string } | undefined;
}

/** The signed-in pilot's picture: their main character, else their Discord avatar, else null. */
export function get_account_portrait(cookies: AstroCookies): { src: string | null; name: string | null } {
    const primary_pilot = cookies.has('primary_pilot') ? JSON.parse(cookies.get('primary_pilot')?.value as string) : null
    if (primary_pilot)
        return { src: get_player_icon(primary_pilot.character_id), name: primary_pilot.character_name }

    const discord_avatar = cookies.has('avatar') ? (cookies.get('avatar')?.value as string) : null
    return { src: discord_avatar?.endsWith('None.png') ? '/images/no_pilot.jpg' : discord_avatar, name: null }
}
