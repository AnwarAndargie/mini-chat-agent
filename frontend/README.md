# Frontend

The Stringer UI, built with React, TypeScript and Vite. It has sign-in and sign-up, a conversation sidebar, and
streamed answers. Each answer shows its research steps as they run, charts of trending searches, citations tied
to a numbered source list, and run details.

## Run

```bash
npm install
npm run dev
```

Set `VITE_API_URL` in `.env` (default `http://localhost:8000`). To run without the backend, start the mock API
first: `npm run mock-api` streams scripted answers in the real event protocol, and any email and password sign
in.

## Scripts

- `npm run dev`: dev server
- `npm run lint`: ESLint
- `npm test`: unit tests (Vitest)
- `npm run build`: type-check (`tsc -b`) and production build
- `npm run preview`: preview the build
- `npm run mock-api`: scripted stand-in for the API on port 8000 (`scripts/demo/mock-api.mjs`)
- `npm run demo:record`: build, then record `docs/demo/stringer-demo.{webm,gif}` with Playwright against the mock
  API; needs `npx playwright install chromium`, and ffmpeg for the GIF
- `npm run demo:screenshots`: build, then take the pictures in `docs/screenshots` the same way

## Layout

- `src/api`: HTTP and SSE clients (`readSseEvents` parses the stream into typed events)
- `src/state`: auth and chat contexts (streaming state, Stop keeps the partial answer)
- `src/components/chat`: `Thread` lists the turns; `Reply` puts one answer together from its research steps, trend
  charts, text and sources; `Home` and `Composer` start a conversation
- `src/lib`: pure helpers with unit tests next to them (citations, turns, formatting) and `tools.ts` (tool labels,
  progress text, de-duplicated sources)
- `src/index.css`: the design tokens for both themes, and the typography of answers

## Design

White, ink and one highlighter yellow. Yellow marks evidence (cited sources, the key finding, search volumes) and
the primary action; it is not used as decoration inside the app's working screens. Type is Schibsted Grotesk,
drawn for a news publisher and served from the bundle, so there are no third-party font requests.
