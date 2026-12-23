// Installs Playwright's Chromium unless one already launches (a cloud
// container brings its own and can't download another).
import { spawnSync } from 'node:child_process'
import { chromium } from 'playwright'
import { launch_chromium } from './browser.mjs'

try {
    await (await launch_chromium(chromium)).close()
} catch {
    process.exit(spawnSync('npx', ['playwright', 'install', 'chromium'], { stdio: 'inherit' }).status ?? 1)
}
