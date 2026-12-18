/**
 * A stand-in for the Stringer API that streams scripted answers.
 *
 *   node scripts/demo/mock-api.mjs            # listens on :8000, where the UI expects the API
 *   PORT=8100 node scripts/demo/mock-api.mjs
 *
 * Lets the UI run (and the demo be recorded) without Supabase, model keys or the
 * MCP server. Any email and password sign in. State is in memory only.
 */

import { createServer } from "node:http"
import { randomUUID } from "node:crypto"
import { pathToFileURL } from "node:url"
import { scenarioFor } from "./scenarios.mjs"

const MODEL = "claude-opus-5-5"
const WORD_DELAY_MS = 40

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

function send(res, status, body) {
    res.writeHead(status, { "content-type": "application/json" })
    res.end(JSON.stringify(body))
}

async function readJson(req) {
    let raw = ""
    for await (const chunk of req) raw += chunk
    return raw ? JSON.parse(raw) : {}
}

function corsHeaders(req) {
    return {
        "access-control-allow-origin": req.headers.origin ?? "*",
        "access-control-allow-credentials": "true",
        "access-control-allow-headers": "authorization, content-type, x-request-id",
        "access-control-allow-methods": "GET, POST, OPTIONS",
    }
}

/** In-memory conversations and messages. */
function createStore() {
    const conversations = new Map()
    return {
        list: () => [...conversations.values()].map(({ messages: _messages, ...c }) => c).reverse(),
        messages: (id) => conversations.get(id)?.messages ?? [],
        ensure(id, firstMessage) {
            if (id && conversations.has(id)) return { conversation: conversations.get(id), created: false }
            const now = new Date().toISOString()
            const conversation = { id: randomUUID(), title: firstMessage.slice(0, 60), created_at: now, updated_at: now, messages: [] }
            conversations.set(conversation.id, conversation)
            return { conversation, created: true }
        },
    }
}

/** Stream one scripted turn as the real API's SSE events. */
async function streamTurn(req, res, store) {
    const { message, conversation_id: requestedId } = await readJson(req)
    const { conversation, created } = store.ensure(requestedId, message)
    const scenario = scenarioFor(message)
    let closed = false
    req.on("close", () => { closed = true })
    const emit = (event) => { if (!closed) res.write(`data: ${JSON.stringify(event)}\n\n`) }

    res.writeHead(200, { "content-type": "text/event-stream", "cache-control": "no-cache" })
    conversation.messages.push({ id: randomUUID(), conversation_id: conversation.id, role: "user", content: message, timestamp: new Date().toISOString() })
    emit({ type: "start", conversation_id: conversation.id, conversation_created: created })

    const started = Date.now()
    const toolCalls = []
    for (const [i, step] of scenario.tools.entries()) {
        const id = `call_${i + 1}`
        emit({ type: "tool_start", id, tool: step.tool })
        await sleep(step.ms)
        const call = { id, tool: step.tool, input: step.input, is_error: false, sources: step.sources, duration_ms: step.ms }
        toolCalls.push(call)
        emit({ type: "tool_end", ...call })
    }

    const firstTokenMs = Date.now() - started
    const words = scenario.answer.split(" ")
    for (const [i, word] of words.entries()) {
        if (closed) return
        emit({ type: "chunk", content: (i ? " " : "") + word })
        await sleep(WORD_DELAY_MS)
    }

    const metrics = {
        provider: "anthropic", model: MODEL, latency_ms: Date.now() - started, time_to_first_token_ms: firstTokenMs,
        model_calls: toolCalls.length + 1, input_tokens: 1800 + 1700 * toolCalls.length, output_tokens: 6 * words.length,
        tool_calls: toolCalls.length, tool_errors: 0,
    }
    const reply = {
        id: randomUUID(), conversation_id: conversation.id, role: "assistant", content: scenario.answer,
        timestamp: new Date().toISOString(), tool_calls: toolCalls, metrics,
    }
    conversation.messages.push(reply)
    conversation.updated_at = reply.timestamp
    emit({ type: "done", conversation_id: conversation.id, conversation_created: created, message_id: reply.id, message: reply, metrics })
    res.end()
}

export function createMockApi() {
    const store = createStore()
    return createServer(async (req, res) => {
        for (const [k, v] of Object.entries(corsHeaders(req))) res.setHeader(k, v)
        if (req.method === "OPTIONS") return res.writeHead(204).end()
        const { pathname } = new URL(req.url, "http://localhost")
        try {
            if (req.method === "POST" && (pathname === "/auth/login" || pathname === "/auth/register")) {
                const { email } = await readJson(req)
                return send(res, 200, { access_token: "demo-token", token_type: "bearer", user_id: "demo-user", email, expires_in: 3600 })
            }
            if (pathname === "/auth/logout") return send(res, 200, { message: "Logged out" })
            if (pathname === "/chat/conversations") return send(res, 200, { conversations: store.list() })
            const messages = pathname.match(/^\/chat\/conversations\/([^/]+)\/messages$/)
            if (messages) return send(res, 200, { conversation_id: messages[1], messages: store.messages(messages[1]) })
            if (req.method === "POST" && pathname === "/chat/message/stream") return await streamTurn(req, res, store)
            if (pathname === "/health/live") return send(res, 200, { status: "ok" })
            return send(res, 404, { detail: "Not found in the demo API" })
        } catch (error) {
            console.error(error)
            if (!res.headersSent) send(res, 500, { detail: "Demo API error" })
            else res.end()
        }
    })
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
    const port = Number(process.env.PORT ?? 8000)
    createMockApi().listen(port, () => console.log(`Stringer demo API on http://localhost:${port}`))
}
