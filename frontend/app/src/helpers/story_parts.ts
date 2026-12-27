import { PAGE_BAR_PHONE } from '@helpers/page_bar'

/**
 * The Alpine scope of a chapter page. On phones a chapter shows one part at a
 * time (`part`), and the address keeps the place. On desktop the whole chapter
 * is there, and `reading` is the part on the screen, for the titles beside it.
 */
export const story_parts = (part_ids: string[]) => `{
    ids: ${JSON.stringify(part_ids)},
    part: 0,
    reading: 0,
    /* Not "phone": the header around the buttons has one of its own. */
    on_phone: false,
    init() {
        const phone = window.matchMedia('${PAGE_BAR_PHONE}')
        const fit = () => {
            this.on_phone = phone.matches
            this.$nextTick(() => window.dispatchEvent(new CustomEvent('page-heading:buttons')))
        }
        phone.addEventListener('change', fit)
        this.stop = () => phone.removeEventListener('change', fit)
        fit()
        this.from_address()
        this.follow()
    },
    destroy() {
        this.stop()
    },
    from_address() {
        const place = this.ids.indexOf(decodeURIComponent(location.hash.slice(1)))
        if (place !== -1) this.part = place
    },
    show(place) {
        this.part = place
        history.replaceState(history.state, '', '#' + this.ids[place])
        this.$nextTick(() => {
            window.scrollTo(0, 0)
            document.getElementById(this.ids[place])?.querySelector('h2')?.focus({ preventScroll: true })
        })
    },
    follow() {
        const line = window.innerHeight / 3
        const passed = this.ids.filter((id) => (document.getElementById(id)?.getBoundingClientRect().top ?? Infinity) <= line)
        this.reading = Math.max(0, passed.length - 1)
    },
}`
