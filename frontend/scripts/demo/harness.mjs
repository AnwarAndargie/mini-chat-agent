/**
 * What the demo scripts share: the built UI served next to the mock API, a browser,
 * and the steps a person takes in the app.
 */

import { dirname, resolve } from "node:path"
import { fileURLToPath } from "node:url"
import { chromium } from "playwright"
import { preview } from "vite"
import { createMockApi } from "./mock-api.mjs"

const API_PORT = 8000 // the API URL the UI is built with by default
const UI_PORT = 4173
const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..")

export const UI_URL = `http://localhost:${UI_PORT}`
export const DOCS_DIR = resolve(ROOT, "../docs")

/** Run `use(browser)` against a fresh demo: every call starts with the same conversations. */
export async function withDemo(use) {
    const api = createMockApi().listen(API_PORT)
    const ui = await preview({ root: ROOT, preview: { port: UI_PORT, strictPort: true, open: false } })
    const browser = await chromium.launch()
    try {
        return await use(browser)
    } finally {
        await browser.close()
        await ui.close()
        api.closeAllConnections()
        await new Promise((done) => api.close(done))
    }
}

/** Sign in with demo credentials. `delay` is the pause between keystrokes. */
export async function signIn(page, { delay = 0 } = {}) {
    await page.goto(`${UI_URL}/auth`)
    await page.getByLabel("Email").pressSequentially("demo@example.com", { delay })
    await page.getByLabel("Password", { exact: true }).pressSequentially("demo-password", { delay })
    await page.getByRole("button", { name: "Sign in", exact: true }).click()
    await page.getByText("What's the story?").waitFor()
}

/** Wait until the answer being written is complete. */
export async function waitForAnswer(page) {
    const stop = page.getByLabel("Stop generating")
    await stop.waitFor()
    await stop.waitFor({ state: "detached", timeout: 30_000 })
}

/** Type a question, send it and wait for the answer. */
export async function ask(page, question, { delay = 0 } = {}) {
    await page.getByLabel("Message").pressSequentially(question, { delay })
    await page.getByLabel("Send").click()
    await waitForAnswer(page)
}
