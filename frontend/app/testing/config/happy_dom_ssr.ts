import { builtinEnvironments, type Environment } from 'vitest/runtime'

// happy-dom for the tests, with modules compiled for the server. Astro only
// renders .astro components from server modules, and Vitest's own happy-dom
// environment compiles them for the browser, where they are empty.
const happy_dom_ssr: Environment = {
    ...builtinEnvironments['happy-dom'],
    name: 'happy-dom-ssr',
    viteEnvironment: 'ssr',
}

export default happy_dom_ssr
