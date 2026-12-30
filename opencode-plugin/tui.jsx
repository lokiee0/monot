// Shows the line that monot writes for each session in the footer of OpenCode's terminal app.
import { readFileSync } from "node:fs"
import { homedir } from "node:os"
import { join } from "node:path"
import { createMemo, createSignal, onCleanup, Show } from "solid-js"

const STATUS = join(process.env.MONOT_HOME || join(homedir(), ".monot"), "status")

export default {
  id: "monot.status",
  setup(context) {
    context.ui.slot({
      append: "prompt.footer.status",
      render: (input) => {
        const [tick, next] = createSignal(0)
        const timer = setInterval(() => next((n) => n + 1), 1000)
        onCleanup(() => clearInterval(timer))
        const line = createMemo(() => {
          tick()
          // The ID comes from the server, which can run on another machine.
          if (!/^\w+$/.test(input.sessionID)) return ""
          try {
            return readFileSync(join(STATUS, input.sessionID), "utf8").trim()
          } catch {
            // A session without a prompt yet.
            return ""
          }
        })
        return (
          // The folder path beside it shrinks first.
          <Show when={input.showDetails && line()}>
            <text fg={context.theme.text.muted} wrapMode="none" truncate flexShrink={0.01}>
              Monot {line()}
            </text>
          </Show>
        )
      },
    })
  },
}
