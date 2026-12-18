# Frontend

The Stringer UI, built with React, TypeScript and Vite. It has sign-in and sign-up, a conversation sidebar, and
streamed answers. Each answer shows a live tool timeline, numbered sources and turn metrics.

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
- `npm run build`: type-check (`tsc -b`) and production build
- `npm run preview`: preview the build
- `npm run mock-api`: scripted stand-in for the API on port 8000 (`scripts/demo/mock-api.mjs`)
- `npm run demo:record`: build, then record `docs/demo/stringer-demo.{webm,gif}` with Playwright against the mock
  API; needs `npx playwright install chromium`, and ffmpeg for the GIF

## Layout

- `src/api`: HTTP and SSE clients (`readSseEvents` parses the stream into typed events)
- `src/state`: auth and chat contexts (streaming state, Stop keeps the partial answer)
- `src/components/chat`: chat area, message bubble, tool timeline, sources, metrics footer
- `src/lib/tools.ts`: tool labels and icons, call descriptions, source de-duplication
