// Runs opencode-plugin/index.js with a made-up OpenCode: node plugin.mjs <session> <prompt> [story]. It prints what the
// plugin did.
import plugin from "../../opencode-plugin/index.js"

const [sessionID, text, story] = process.argv.slice(2)
const hooks = {}
const said = []
const calls = []
const servers = new Map()
let command
let wake
const events = []
const emit = (type) => {
  events.push({ type, data: { sessionID } })
  wake?.()
}
const hook = async (name, run) => void (hooks[name] = run)
const ctx = {
  app: { version: "2.7.0" },
  session: { hook, synthetic: async (message) => void said.push(message) },
  tool: { hook },
  mcp: { transform: async (run) => run(servers) },
  command: { transform: async (run) => run({ add: (c) => (command = c) }) },
  event: {
    async *subscribe({ signal }) {
      while (!signal.aborted) {
        while (events.length) yield events.shift()
        await new Promise((resolve) => {
          wake = resolve
          signal.addEventListener("abort", resolve)
        })
      }
    },
  },
  experimental: {
    generate: {
      text: async ({ model, prompt }) => {
        calls.push({ model, prompt })
        if (prompt.includes("You pick memories")) return { text: '{"ids": ["m1"]}' }
        throw Object.assign(new Error("made-up limit"), { _tag: "SessionError" })
      },
    },
  },
}
const until = async (done) => {
  for (let i = 0; i < 500 && !done(); i++) await new Promise((resolve) => setTimeout(resolve, 20))
}

const stop = await plugin.setup(ctx)
const prompt = { text }
const steps = {}
const step = async (name, run) => {
  const before = said.length
  await run()
  steps[name] = said.slice(before)
}
const context = (...ids) =>
  hooks.context({ sessionID, model: { providerID: "acme", id: "made-up-model" }, messages: ids.map((id) => ({ id, role: "user" })) })
const finish = async () => {
  await stop()
  console.log(JSON.stringify({ steps, calls, unchanged: prompt.text === text, mcp: servers.get("monot"), command: command.name }))
  process.exit()
}
if (story === "archived after a restart") {
  emit("session.archived")
  await until(() => calls.length)
  await finish()
}
if (story === "late recall") {
  await step("prompt", () => hooks.prompt({ sessionID, messageID: "msg_p", prompt }))
  await context("msg_p")
  await until(() => calls.length)
  await finish()
}
if (story === "compacted") {
  await step("prompt", () => hooks.prompt({ sessionID, messageID: "msg_p", prompt }))
  hooks.compaction({ sessionID })
  for (let i = 0; i < 2; i++) await hooks["experimental.step"]({ sessionID, messages: [] })
  await finish()
}
if (story === "three prompts") {
  await step("rejected", () => hooks.prompt({ sessionID, messageID: "msg_x", prompt: { text: `${text}, REJECTED` } }))
  await step("first", () => hooks.prompt({ sessionID, messageID: "msg_p", prompt }))
  await step("second", () => hooks.prompt({ sessionID, messageID: "msg_q", prompt: { text: `${text}, and the one after it` } }))
  await context("msg_of_an_older_turn", "msg_p", "msg_q")
  await until(() => calls.length > 1)
  await new Promise((resolve) => setTimeout(resolve, 400))
  await hooks["experimental.idle"]({ sessionID, background: [] })
  await step("third", () => hooks.prompt({ sessionID, messageID: "msg_r", prompt }))
  await step("fourth", () => hooks.prompt({ sessionID, messageID: "msg_s", prompt }))
  await finish()
}
await step("prompt", () => hooks.prompt({ sessionID, messageID: "msg_p", prompt }))
await step("context", () => context("msg_p"))
if (process.env.WAIT_PICK) await until(() => calls.length)
// The pick job writes its file after the call.
await new Promise((resolve) => setTimeout(resolve, 400))
const tool = { sessionID, tool: "shell", input: { command: "ls" }, status: "completed" }
await step("tool", () => hooks["execute.after"](tool))
await step("other", () => hooks["execute.after"]({ ...tool, sessionID: "ses_of_another_folder" }))
await step("again", () => hooks.prompt({ sessionID, messageID: "msg_q", prompt: { text: "<task-notification>done</task-notification>" } }))
await hooks["experimental.idle"]({ sessionID, background: [] })
emit("session.archived")
if (process.env.WAIT_PICK) await until(() => calls.length > 1)
await step("usage", () => command.execute({ sessionID, prompt: { text: " help " } }))
await step("off", () => command.execute({ sessionID, prompt: { text: "off" } }))
await finish()
