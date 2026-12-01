// Drives the cline-hooks pi bridge extension against a fake pi.
// Usage: node pi_extension_harness.mjs <extension.ts> <tool-input.json> [steps.json]
// Runs one tool_call then its tool_result; then a session_start and a session_compact; prints { queued, notified, input, blocked, content, structuredContent } as JSON.
import { execSync } from 'node:child_process'
import { readFileSync, writeFileSync } from 'node:fs'
import { pathToFileURL } from 'node:url'

// With steps.json (a list of { event, payload }), it instead fires those events in order and prints { queued, results } with each handler's return value.
// A step may set `defer` (do not wait for the handler until a later { join: true } step), `writeFile` (create that file, releasing a hook that waits for it)
// `render` ({ content, expanded, width, outputPad }: renders that custom message and records its lines, or null for pi's default), `session` ({ leafId, entries }: the session leaf and projected entries later events see) or `shell` (a command run in the cwd).
// HARNESS_CWD sets the cwd the handlers see.
const [script, inputFile, stepsFile] = process.argv.slice(2)
const handlers = {}
const queued = []
const notified = []
let session = { leafId: null, entries: [] }
let renderer
const pi = { registerMessageRenderer: (_type, render) => (renderer = render), on: (event, handler) => (handlers[event] = handler), sendMessage: (message) => queued.push(message.content) }
const ctx = {
  cwd: process.env.HARNESS_CWD ?? '/work/project',
  ui: { notify: (message) => notified.push(message) },
  getContextUsage: () => undefined,
  sessionManager: {
    getSessionId: () => 's1',
    getSessionFile: () => '',
    getSessionName: () => '',
    getLeafId: () => session.leafId,
    buildSessionProjection: () => ({ entries: session.entries, messages: [] }),
  },
}
const input = JSON.parse(readFileSync(inputFile, 'utf8'))
const module = await import(pathToFileURL(script).href)
module.default(pi)
if (stepsFile) {
  const results = []
  const deferred = []
  for (const { event, payload, defer, join, writeFile, shell, render, session: next } of JSON.parse(readFileSync(stepsFile, 'utf8'))) {
    if (writeFile) writeFileSync(writeFile, '')
    if (next) session = next
    if (shell) execSync(shell, { cwd: ctx.cwd })
    if (join) await Promise.all(deferred)
    if (render) {
      const theme = { fg: (color, text) => `<${color}>${text}</${color}>` }
      const component = renderer({ content: render.content }, { expanded: render.expanded, outputPad: render.outputPad ?? 0, keyHint: (_id, text) => `[ctrl+o ${text}]` }, theme)
      results.push(component ? component.render(render.width) : null)
    }
    if (!event) continue
    const index = results.push(null) - 1
    const run = Promise.resolve(handlers[event]?.(payload, ctx)).then((value) => (results[index] = value ?? null))
    if (defer) deferred.push(run)
    else await run
  }
  await Promise.all(deferred)
  console.log(JSON.stringify({ queued, results }))
  process.exit(0)
}
const call = { toolName: 'delegate_agent', toolCallId: 'c1', input }
const callResult = await handlers.tool_call(call, ctx)
const result = await handlers.tool_result(
  { ...call, content: [{ type: 'text', text: 'done' }], structuredContent: { ok: true }, isError: false },
  ctx,
)
await handlers.session_start({ reason: 'startup' }, ctx)
await handlers.session_compact({}, ctx)
console.log(JSON.stringify({ queued, notified, input: call.input, blocked: callResult?.block === true, content: result?.content ?? null, structuredContent: result?.structuredContent ?? null }))
