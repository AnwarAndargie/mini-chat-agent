/**
 * Records the README demo: sign in, ask what's trending, follow up, all against the
 * mock API, so the recording needs no keys and looks the same every time.
 *
 *   npm run demo:record        # builds the UI, then writes docs/demo/stringer-demo.{webm,gif}
 *
 * Needs Playwright's Chromium (npx playwright install chromium) and, for the GIF, ffmpeg.
 */

import { execFileSync } from "node:child_process"
import { mkdirSync, renameSync, rmSync } from "node:fs"
import { join } from "node:path"
import { ask, DOCS_DIR, signIn, waitForAnswer, withDemo } from "./harness.mjs"

const OUT_DIR = join(DOCS_DIR, "demo")
const SIZE = { width: 1280, height: 800 }

async function performDemo(page) {
    await signIn(page, { delay: 30 })
    await page.waitForTimeout(1200)
    await page.getByText("What's trending in the US right now, and why?").click()
    await waitForAnswer(page)
    await page.getByRole("link", { name: "The Harbor Post" }).first().hover()
    await page.waitForTimeout(1800)
    await ask(page, "How does that compare with the UK?", { delay: 35 })
    await page.waitForTimeout(3000)
}

function toGif(video, gif) {
    const filters = "fps=10,scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=64:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle"
    execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-i", video, "-vf", filters, gif])
}

async function recordVideo(browser, video) {
    const dir = join(OUT_DIR, ".raw")
    const context = await browser.newContext({ viewport: SIZE, colorScheme: "light", recordVideo: { dir, size: SIZE } })
    const page = await context.newPage()
    await performDemo(page)
    await context.close() // finishes the video file
    renameSync(await page.video().path(), video)
    rmSync(dir, { recursive: true, force: true })
}

mkdirSync(OUT_DIR, { recursive: true })
const video = join(OUT_DIR, "stringer-demo.webm")
const gif = join(OUT_DIR, "stringer-demo.gif")
await withDemo((browser) => recordVideo(browser, video))
console.log(`video: ${video}`)
try {
    toGif(video, gif)
    console.log(`gif:   ${gif}`)
} catch {
    console.warn("ffmpeg not found or failed; kept the video only")
}
