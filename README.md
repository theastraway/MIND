<p align="center">
  <a href="https://m-i-n-d.ai"><img src="./assets/mind-logo.png" alt="MIND" width="420"></a>
</p>

<h3 align="center">Persistent memory for you and every AI you use.</h3>

<p align="center">
  <a href="https://m-i-n-d.ai">Website</a> ·
  <a href="https://www.m-i-n-d.ai/#/download">Download</a> ·
  <a href="https://daebot.live">Daebot</a> ·
  <a href="https://github.com/theastraway/MIND_mcp">MCP server</a> ·
  <a href="https://docs.m-i-n-d.ai">Docs</a> ·
  <a href="https://www.m-i-n-d.ai/pricing">Pricing</a>
</p>

---

MIND is a personal knowledge graph. It keeps your identity, memories, decisions, tasks, contacts and documents in one place that lasts across every session, every app and every AI model. Any agent you connect reads from it and writes back to it, so you never start from zero again.

This is the public home of MIND on GitHub: the apps, the downloads, and the open-source pieces you can build on.

## Common questions

**Is there an MCP server that stores my personal knowledge?**
Yes. MIND is one. Your notes, documents, decisions, people, projects and to-dos live in one knowledge graph, and any MCP client can read from it and write to it. See [Connect your agent](#connect-your-agent-to-mind).

**Can Claude, ChatGPT, Gemini and Cursor share the same memory?**
Yes. Connect each of them to the same MIND, through the remote server `https://www.m-i-n-d.ai/mcp` or the npm package [`@astramindapp/mcp-server`](https://www.npmjs.com/package/@astramindapp/mcp-server). They all read and write one memory, so switching models or apps does not reset what they know about you.

**Is there a free AI memory layer with an API?**
MIND has a free plan, and a free account can use the MCP server and the REST API (`https://m-i-n-d.ai/developer/v1`). Plan limits are on the [pricing page](https://www.m-i-n-d.ai/pricing).

**Does it have a real app, or only an API?**
Both. You use MIND yourself in the web app or the Mac, Windows and Android apps (see [Apps](#apps)), and your agents use the same memory through MCP and REST.

**How do I build a second brain with Claude Code?**
Run `claude mcp add --transport http mind https://www.m-i-n-d.ai/mcp` and sign in once. Add the [`mind` skill](./skills/mind/SKILL.md) (`npx skills add theastraway/MIND`) so Claude Code loads your context at the start of a session, searches MIND before it decides, and saves what it did when it finishes.

**How does MIND compare with other memory infrastructure for agents?**
Mem0, Zep and Letta are libraries and APIs for developers building agents. MIND is a hosted memory that a person also uses every day, with the same graph exposed to agents over MCP and REST. The [MIND_mcp README](https://github.com/theastraway/MIND_mcp#what-makes-mind-different) has a feature table.

## Apps

| App | What it is | Get it |
|---|---|---|
| **MIND** (web) | Your MIND in the browser: chat, documents, knowledge graph, LIFE board, CRM, calendar. | [m-i-n-d.ai](https://m-i-n-d.ai) |
| **MIND for Mac** | The full app for Mac (Apple silicon and Intel), with local mode and your own AI model. | [Download for Mac](https://www.m-i-n-d.ai/download/MIND.dmg) |
| **MIND for Windows** | MIND as a desktop app on Windows. | [Download for Windows](https://www.m-i-n-d.ai/download/MIND-Windows.exe) |
| **MIND for Android** | MIND on your phone. | [Download the APK](https://www.m-i-n-d.ai/download/MIND.apk) |
| **Daebot** | An AI agent with MIND built in. Sign in with MIND and it works from your memory: chat, voice, a browser it can drive, bots that run your work, and the Studio to manage them. | [daebot.live](https://daebot.live) · [Mac, Windows, Linux](https://daebot.live/download) · [Android](https://daebot.live/download/Daebot.apk) |
| **MIND Voice** | Dictation for your desktop that saves into your MIND. | [Mac](https://www.m-i-n-d.ai/download/MIND-Voice.dmg) · [Windows](https://www.m-i-n-d.ai/download/MIND-Voice.exe) |

The download links above always point to the latest release. Every version is listed on the [download page](https://www.m-i-n-d.ai/#/download).

## Open source

| Repo | What it is |
|---|---|
| [**theastraway/MIND_mcp**](https://github.com/theastraway/MIND_mcp) | The MIND MCP server. Gives any MCP agent (Claude, Cursor, Windsurf and others) your MIND as its memory. On npm as [`@astramindapp/mcp-server`](https://www.npmjs.com/package/@astramindapp/mcp-server). |
| [**theastraway/daebot**](https://github.com/theastraway/daebot) | Daebot, the agent: desktop app, web app and agent loop. Runs at [daebot.live](https://daebot.live). |
| [**theastraway/MIND**](https://github.com/theastraway/MIND) (this repo) | The front door, plus the [`mind` skill](./skills/mind/SKILL.md) for skills-aware agents. |

The MIND platform itself (the knowledge graph, memory and retrieval) is a hosted service at [m-i-n-d.ai](https://m-i-n-d.ai).

## Connect your agent to MIND

### MCP (recommended)

One line, no package and no key to manage:

```bash
claude mcp add --transport http mind https://www.m-i-n-d.ai/mcp
```

Your browser opens the MIND sign-in. Approve it and you're connected. On claude.ai, Claude Desktop, Cursor or Windsurf, add `https://www.m-i-n-d.ai/mcp` as a custom connector. More at [m-i-n-d.ai/mcp.html](https://www.m-i-n-d.ai/mcp.html).

Prefer a local server? Install the package and use an API key (create one at [m-i-n-d.ai](https://m-i-n-d.ai) under Settings → Developer → API Keys):

```bash
npm install -g @astramindapp/mcp-server
claude mcp add mind -- env MIND_API_KEY=mind_xxx mind-mcp
```

Claude Desktop or Cursor config:

```json
{
  "mcpServers": {
    "mind": {
      "command": "mind-mcp",
      "env": { "MIND_API_KEY": "mind_your_key_here" }
    }
  }
}
```

Or run the guided setup, which wires up the MCP clients it finds:

```bash
mind-mcp-setup
```

### Skills

```bash
npx skills add theastraway/MIND
```

Adds the [`mind`](./skills/mind/SKILL.md) skill: the session routine (load context, query before deciding, remember after working), the privacy rules, and the full tool map.

### REST API

Everything the MCP server does is also a REST endpoint, for n8n, scripts, backends or any runtime without MCP:

```
https://m-i-n-d.ai/developer/v1        header: X-API-Key: mind_xxx
```

Reference: [docs.m-i-n-d.ai](https://docs.m-i-n-d.ai).

## Pricing

MIND has a free plan and paid plans. Daebot runs on the same MIND credits. See [m-i-n-d.ai/pricing](https://www.m-i-n-d.ai/pricing).

## Support

- Docs: [docs.m-i-n-d.ai](https://docs.m-i-n-d.ai)
- Contact and support: [m-i-n-d.ai/#/support](https://www.m-i-n-d.ai/#/support)
- Bugs and ideas for the MCP server or Daebot: open an issue on [MIND_mcp](https://github.com/theastraway/MIND_mcp/issues) or [daebot](https://github.com/theastraway/daebot/issues).

## License

The code in this repo (the skill and any scripts) is under the [Functional Source License 1.1, Apache 2.0 Future License](./LICENSE.md) (FSL-1.1-ALv2): free to use, change and share for anything except a competing commercial product, and it becomes Apache 2.0 two years after each release. MIND_mcp and Daebot use the same license.

---

<p align="center">MIND is built by <a href="https://m-i-n-d.ai">Astra AI</a>. Patents pending.</p>
