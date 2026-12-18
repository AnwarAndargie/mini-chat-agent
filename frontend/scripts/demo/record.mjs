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
import { dirname, join, resolve } from "node:path"
import { fileURLToPath } from "node:url"
import { chromium } from "playwright"
import { preview } from "vite"
import { createMockApi } from "./mock-api.mjs"

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..")
const OUT_DIR = resolve(ROOT, "../docs/demo")
const API_PORT = 8000 // the API URL the UI is built with by default
const UI_PORT = 4173
const SIZE = { width: 1280, height: 800 }

const pause = (page, ms) => page.waitForTimeout(ms)

async function ask(page, question) {
    const box = page.getByLabel("Message")
    await box.click()
    await box.pressSequentially(question, { delay: 35 })
    await pause(page, 300)
    await page.getByLabel("Send").click()
    await page.getByLabel("Stop generating").waitFor()
    await page.getByLabel("Stop generating").waitFor({ state: "detached", timeout: 30_000 })
}

async function performDemo(page) {
    await page.goto(`http://localhost:${UI_PORT}/auth`)
    await pause(page, 800)
    await page.getByPlaceholder("m@example.com").pressSequentially("demo@stringer.dev", { delay: 30 })
    await page.getByPlaceholder("••••••").pressSequentially("demo-password", { delay: 25 })
    await page.getByRole("button", { name: "Sign In" }).click()

    await page.getByText("What's happening right now?").waitFor()
    await pause(page, 1200)
    await page.getByText("What's trending in the US right now, and why?").click()
    await pause(page, 400)
    await page.getByLabel("Send").click()
    await page.getByText("Sources", { exact: true }).first().waitFor({ timeout: 30_000 })
    await pause(page, 2500)

    await ask(page, "How does that compare with the UK?")
    await pause(page, 3000)
}

function toGif(video, gif) {
    const filters = "fps=12,scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4"
    execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-i", video, "-vf", filters, gif])
}

async function main() {
    mkdirSync(OUT_DIR, { recursive: true })
    const api = createMockApi().listen(API_PORT)
    const ui = await preview({ root: ROOT, preview: { port: UI_PORT, strictPort: true, open: false } })
    const browser = await chromium.launch()
    try {
        const videoDir = join(OUT_DIR, ".raw")
        const context = await browser.newContext({ viewport: SIZE, recordVideo: { dir: videoDir, size: SIZE } })
        const page = await context.newPage()
        await performDemo(page)
        await context.close() // finishes the video file
        const video = join(OUT_DIR, "stringer-demo.webm")
        renameSync(await page.video().path(), video)
        rmSync(videoDir, { recursive: true, force: true })
        console.log(`video: ${video}`)
        try {
            toGif(video, join(OUT_DIR, "stringer-demo.gif"))
            console.log(`gif:   ${join(OUT_DIR, "stringer-demo.gif")}`)
        } catch {
            console.warn("ffmpeg not found or failed; kept the video only")
        }
    } finally {
        await browser.close()
        await new Promise((done) => ui.httpServer.close(done))
        api.close()
    }
}

main().catch((error) => {
    console.error(error)
    process.exit(1)
})
