/**
 * Takes the screenshots in docs/screenshots against the mock API, so they need no keys
 * and look the same every time.
 *
 *   npm run demo:screenshots   # builds the UI, then writes docs/screenshots/*.png
 *
 * Needs Playwright's Chromium (npx playwright install chromium).
 */

import { mkdirSync, readFileSync } from "node:fs"
import { join } from "node:path"
import { ask, DOCS_DIR, signIn, UI_URL, waitForAnswer, withDemo } from "./harness.mjs"

const OUT_DIR = join(DOCS_DIR, "screenshots")
const DESKTOP = { viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 }
const PHONE = { viewport: { width: 402, height: 874 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true }
const COVER = { viewport: { width: 1600, height: 1200 }, deviceScaleFactor: 1.5 }

const TRENDS_QUESTION = "What's trending in the US right now, and why?"
const COMPARE_QUESTION = "Compare what's trending in the US and the UK"

const file = (name) => join(OUT_DIR, `${name}.png`)

/** Let entrance animations end and keep the pointer off anything that reacts to it. */
async function shoot(page, name) {
    await page.mouse.move(0, 0)
    await page.waitForTimeout(900)
    await page.screenshot({ path: file(name) })
    console.log(file(name))
}

async function openPage(browser, options, colorScheme = "light") {
    const context = await browser.newContext({ ...options, colorScheme })
    return context.newPage()
}

async function shootDesktop(browser) {
    const page = await openPage(browser, DESKTOP)
    await page.goto(`${UI_URL}/auth`)
    await shoot(page, "sign-in")
    await signIn(page)
    await shoot(page, "home")
    await page.getByText(TRENDS_QUESTION).click()
    await page.getByText("Searching the news…").waitFor()
    await shoot(page, "working")
    await waitForAnswer(page)
    await shoot(page, "answer")
}

async function shootDark(browser) {
    const page = await openPage(browser, DESKTOP, "dark")
    await signIn(page)
    await ask(page, COMPARE_QUESTION)
    await shoot(page, "compare-dark")
}

async function shootPhone(browser) {
    const page = await openPage(browser, PHONE)
    await signIn(page)
    await shoot(page, "phone-home")
    await ask(page, TRENDS_QUESTION)
    await shoot(page, "phone-answer")
}

/** One picture for a portfolio or listing: the desktop and phone screenshots together, 4:3. */
async function shootCover(browser) {
    const page = await openPage(browser, COVER)
    const image = (name) => `data:image/png;base64,${readFileSync(file(name)).toString("base64")}`
    await page.goto(`${UI_URL}/auth`) // for the app's font and colors
    await page.evaluate(({ desktop, phone }) => {
        document.body.innerHTML = `
            <div style="position:relative; height:100vh; overflow:hidden; background:var(--highlight); color:var(--highlight-foreground)">
                <div style="position:absolute; left:80px; top:76px; right:80px">
                    <p style="font-size:104px; line-height:1; font-weight:800; letter-spacing:-0.045em">Stringer</p>
                    <p style="margin-top:18px; font-size:36px; line-height:1.2; font-weight:500; letter-spacing:-0.015em">What's trending, why, and where it came from.</p>
                </div>
                <img src="${desktop}" style="position:absolute; left:80px; top:304px; width:1340px; border-radius:20px; box-shadow:0 0 0 1px rgb(0 0 0/.12), 0 40px 80px -24px rgb(0 0 0/.35)">
                <img src="${phone}" style="position:absolute; right:64px; bottom:56px; width:330px; border-radius:44px; border:10px solid #161612; box-shadow:0 40px 80px -20px rgb(0 0 0/.5)">
            </div>`
    }, { desktop: image("answer"), phone: image("phone-answer") })
    await shoot(page, "cover")
}

mkdirSync(OUT_DIR, { recursive: true })
for (const task of [shootDesktop, shootDark, shootPhone, shootCover]) await withDemo(task)
