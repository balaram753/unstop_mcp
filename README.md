# unstop_mcp

Let your AI agent find hackathons, competitions, jobs, internships and scholarships on [Unstop](https://unstop.com), and rank them for you.

Works with Claude, Codex, Antigravity, Gemini CLI, VS Code, Cursor, Windsurf, OpenCode and other apps that support local MCP servers.

Free, read-only, and no Unstop login or API key. This is an unofficial project, not affiliated with Unstop.

## Set up

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Git](https://git-scm.com/downloads). uv gets the right Python version if you don't have it.

2. Install the server, then check that it prints a version number:

   ```
   uv tool install git+https://github.com/balaram753/unstop_mcp
   unstop-mcp --version
   ```

   The first run can take a while. If the second command isn't found, run `uv tool update-shell` and open a new terminal.

3. Add it to your agent, using the matching section below.

4. Start a new session and ask: *"Which AI hackathons on Unstop close this week?"*

### One command

**Claude Code**

```
claude mcp add --scope user unstop -- unstop-mcp
```

**Codex**

```
codex mcp add unstop -- unstop-mcp
```

**Antigravity CLI**

```
agy mcp add unstop -- unstop-mcp
```

**Gemini CLI**

```
gemini mcp add --scope user unstop unstop-mcp
```

### Config file

Antigravity, Cursor, Windsurf, Claude Desktop and many others use this format. If the file already has an `mcpServers` section, add only the `unstop` part to it.

```json
{
  "mcpServers": {
    "unstop": {
      "command": "unstop-mcp",
      "args": []
    }
  }
}
```

| App | Where it goes |
|---|---|
| Antigravity | `~/.gemini/config/mcp_config.json`. In the IDE: agent panel `...` > MCP Servers > Manage MCP Servers > View raw config |
| Cursor | `~/.cursor/mcp.json` |
| Windsurf | `~/.codeium/windsurf/mcp_config.json` |
| Claude Desktop | Settings > Developer > Edit Config |

**VS Code** uses `servers` instead of `mcpServers`. Put this in `.vscode/mcp.json`, or run "MCP: Open User Configuration" to add it everywhere:

```json
{
  "servers": {
    "unstop": {
      "command": "unstop-mcp",
      "args": []
    }
  }
}
```

**OpenCode 2** has its own format. Put this in `~/.config/opencode/opencode.json`, or in `opencode.json` in a project. Keep the `protocol` line: without it, OpenCode can give up while the server is still starting.

```json
{
  "mcp": {
    "servers": {
      "unstop": {
        "type": "local",
        "command": ["unstop-mcp"],
        "protocol": "legacy"
      }
    }
  }
}
```

**Any other agent:** add a local (stdio) MCP server with the command `unstop-mcp` and no arguments.

### If it doesn't connect

- Restart the agent after installing, so it sees the new command.
- If it still can't find `unstop-mcp`, use the full path as the command. `uv tool dir --bin` prints the folder it is in.
- `gemini mcp list` may say "Disconnected" because it waits only 5 seconds. Start Gemini CLI and check with `/mcp` instead.
- Some agents only start MCP servers in folders you have marked as trusted.
- Menus and file locations change, so check your app's MCP docs if one doesn't match.

## What you can ask

| Ask | Tool |
|---|---|
| "Find online cybersecurity hackathons" | `search_opportunities` |
| "Python internships in Bangalore" | `search_opportunities` |
| "Who can enter this one?" (with an Unstop link) | `get_opportunity` |
| "What closes in the next 3 days?" | `closing_soon` |
| "What on Unstop suits me?" | `match_me` |

## Get personal matches

Tell your agent: *"Set up my Unstop match profile"* and give it your course, skills and interests. In an app that can't write files, such as a plain chat, create the file yourself.

It lives at `.unstop-mcp/profile.json` in your home folder (`C:\Users\you` on Windows, `~` on Mac and Linux):

```json
{
  "level": "student",
  "graduation_year": 2028,
  "course": "btech",
  "skills": ["Python", "Machine Learning"],
  "interests": ["ai", "cybersecurity"],
  "city": "Pune",
  "open_to_travel": false,
  "types": ["hackathons", "internships"]
}
```

- Only `skills` or `interests` is required.
- `level` is `school`, `student`, `fresher` or `professional`.
- `types` can include `hackathons`, `competitions`, `jobs`, `internships` and `scholarships`.
- To keep the file somewhere else, set the `UNSTOP_PROFILE` environment variable.

The server never sends your profile to Unstop. Your AI app does see the match results and reasons.

Scores are out of 100: skills 50, interests 20, location 20, eligibility 10. Listings that clearly exclude your level or graduation year are left out.

## Good to know

- **Check the listing page before you apply or pay.** Course limits only produce a warning, and marks, gender and college limits are not checked. Scores don't read descriptions, so a mislabelled listing can rank well.
- **A few listings can be missed.** Unstop's own pages leave some out (about 1-7% in testing). Results show how many were checked.
- **Prizes are the organiser's own figures** and can include credits or goods.
- **Fees can hide in descriptions.** `entry_fee` is the listed fee, with no currency because the data gives none. `fee_warning` appears when only the description mentions one. It is a text match, so it can be wrong, and no warning does not prove an event is free.
- **It can break.** It uses the undocumented public endpoints behind Unstop's own pages, which can change without notice.
- **Be considerate.** The server makes at most two requests at a time and keeps listings for 30 minutes. Please keep those limits if you change it.
- **Terms.** On 2026-12-29, `robots.txt` allowed `/api/public/`, and a keyword check of [Unstop's terms](https://unstop.com/legal/terms-of-use) found no clause on scraping or automated access. The terms say users must be 18 or over. This is not legal advice, so read them yourself.

## Update or remove

Close your agents first, because Windows can't replace a program that is running.

```
uv tool upgrade unstop-mcp
uv tool uninstall unstop-mcp
```

After uninstalling, also remove `unstop` from your agent, for example with `claude mcp remove unstop -s user`.

## Develop

```
git clone https://github.com/balaram753/unstop_mcp
cd unstop_mcp
uv run pytest
```

Issues and pull requests are welcome.

## License

[MIT](LICENSE)
