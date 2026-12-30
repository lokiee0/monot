// Connects OpenCode to the monot program. Each hook runs `monot <hook> --opencode` with one line of JSON, and monot
// decides everything. It answers in lines of JSON: a text for the session, a job to run, or a prompt for the model.
import { spawn } from "node:child_process"
import { homedir } from "node:os"
import { createInterface } from "node:readline"

const HOOK_MS = 5000
const OFF =
  "Monot is off in OpenCode. Install or update it: curl -fsSL https://raw.githubusercontent.com/rajnandan1/monot/main/install.sh | sh"
const USAGE = "Type /monot off or /monot import."
const env = { ...process.env, PATH: `${homedir()}/.local/bin:${process.env.PATH ?? ""}` }

// Nothing that fails here may keep a prompt or a tool call from the user, or stop the server.
const safe =
  (run) =>
  async (...args) => {
    try {
      return await run(...args)
    } catch {}
  }

export default {
  id: "monot",
  async setup(ctx) {
    const running = new Set()
    // The sessions that had a prompt here. The events of every folder come to the plugin of each folder.
    const ours = new Set()
    const captured = new Map()
    const compacted = new Set()
    let toldOff = false
    // The prompts that were in no request yet. The first request with a prompt names the model for its pick. A prompt
    // that OpenCode rejects is in no request, so its pick never runs.
    const waiting = new Map()

    // The user's own login makes the call, and monot gets the text or the reason.
    const generate = async ({ id, model, prompt }) => {
      try {
        const { text } = await ctx.experimental.generate.text({ model, prompt })
        return { id, text }
      } catch (e) {
        return { id, error: String(e?.message || e), kind: e?._tag ?? e?.name }
      }
    }

    // Gives the texts for the session, or null from a program that is missing or older than OpenCode support: each hook
    // of a newer one prints a line. After `limit` it gives the texts so far.
    const monot = (args, input, limit, model) =>
      new Promise((resolve) => {
        const texts = []
        let answered = false
        const child = spawn("monot", [...args, "--opencode"], { env, stdio: ["pipe", "pipe", "ignore"] })
        const timer = limit && setTimeout(() => resolve([...texts]), limit)
        const end = () => {
          clearTimeout(timer)
          running.delete(child)
          resolve(answered ? texts : null)
        }
        const send = (line) => child.stdin.writable && child.stdin.write(JSON.stringify(line) + "\n")
        const read = safe(async (text) => {
          const line = JSON.parse(text)
          answered = true
          if (line.job) await job(line.job, line.input, model)
          else if (line.prompt) send(await generate(line))
          else if (line.text || line.later) texts.push(line)
        })
        running.add(child)
        child.on("error", end)
        child.stdin.on("error", () => {})
        createInterface({ input: child.stdout }).on("line", read).on("close", end)
        send(input)
      })

    const job = async (args, input, model) => {
      if (args[0] === "pick") input.model = await model
      await monot(args, input)
    }

    const hook = (name, sessionID, input, model) =>
      monot([name], { session_id: sessionID, version: ctx.app.version, ...input }, HOOK_MS, model)

    const say = async (sessionID, texts) => {
      for (const { text, description } of texts ?? []) {
        const shown = description ? { description } : {}
        await ctx.session.synthetic({ sessionID, text, ...shown, metadata: { source: "monot" }, resume: false })
      }
    }

    const recall = async (sessionID, input, model) => {
      ours.add(sessionID)
      compacted.delete(sessionID)
      // The end of the last turn drops the memories that wait for its tool calls. What it told the user shows now.
      const left = await captured.get(sessionID)
      captured.delete(sessionID)
      const texts = await hook("recall", sessionID, input, model)
      if (texts) return say(sessionID, [...(left ?? []), ...texts])
      if (!toldOff) await say(sessionID, [{ text: OFF, description: OFF }])
      toldOff = true
    }

    await ctx.session.hook(
      "prompt",
      safe(async ({ sessionID, messageID, prompt }) => {
        const count = (list) => list?.length ?? null
        const { text, files, agents } = prompt
        const model = new Promise((resolve) => waiting.set(messageID, resolve))
        const input = { prompt: text, prompt_id: messageID, files: count(files), agents: count(agents) }
        await recall(sessionID, input, model)
      }),
    )
    await ctx.session.hook("context", ({ model, messages }) => {
      for (const { id } of messages) {
        waiting.get(id)?.(`${model.providerID}/${model.id}`)
        waiting.delete(id)
      }
    })
    await ctx.tool.hook(
      "execute.after",
      safe(async ({ sessionID, tool, input, status }) => {
        if (ours.has(sessionID)) await say(sessionID, await hook("deliver", sessionID, { tool, tool_input: input, status }))
      }),
    )
    // A compaction takes the habits out of the context, so they come back before the next step.
    await ctx.session.hook("compaction", ({ sessionID }) => {
      if (ours.has(sessionID)) compacted.add(sessionID)
    })
    await ctx.session.hook(
      "experimental.step",
      safe(async ({ sessionID, messages }) => {
        if (!compacted.has(sessionID)) return
        const texts = (await hook("handoff", sessionID)) ?? []
        // The summary is not in use yet: OpenCode can write it some steps before.
        if (texts[0]?.later) return
        compacted.delete(sessionID)
        for (const text of texts) messages.push({ ...text, metadata: { source: "monot" } })
      }),
    )
    const capture = (sessionID, ended) => {
      if (ours.has(sessionID)) captured.set(sessionID, hook("capture", sessionID, { ended }))
    }
    await ctx.session.hook("experimental.idle", ({ sessionID }) => capture(sessionID, "idle"))

    await ctx.mcp.transform((servers) =>
      servers.set("monot", {
        type: "local",
        command: ["sh", "-c", 'PATH="$HOME/.local/bin:$PATH"; exec monot mcp --opencode'],
      }),
    )
    await ctx.command.transform((commands) =>
      commands.add({
        name: "monot",
        description: "Monot: off turns it off in this session, import saves the facts of old sessions",
        execute: safe(async ({ sessionID, prompt }) => {
          const asked = prompt.text.trim().toLowerCase()
          if (asked === "import") return recall(sessionID, { prompt: "monot import", command: true })
          // The end of the last turn writes its record first.
          await captured.get(sessionID)
          await say(sessionID, asked === "off" ? await hook("off", sessionID) : [{ text: USAGE, description: USAGE }])
        }),
      }),
    )

    const stop = new AbortController()
    const follow = safe(async () => {
      for await (const { type, data } of ctx.event.subscribe({ signal: stop.signal })) {
        if (type === "session.execution.failed") capture(data.sessionID, "failed")
        if (type === "session.execution.interrupted") capture(data.sessionID, "interrupted")
        // Also for a session whose last prompt came before the server started.
        if (type === "session.archived" || type === "session.deleted") hook("extract", data.sessionID)
      }
    })
    follow()
    // A job of monot ends when its input ends.
    return () => {
      stop.abort()
      for (const child of running) child.stdin.end()
    }
  },
}
