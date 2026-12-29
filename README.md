# unstop_mcp

Ask Claude to find hackathons, competitions, jobs, internships and scholarships on [Unstop](https://unstop.com), and rank them for you.

Free, read-only, and no Unstop login or API key. This is an unofficial project, not affiliated with Unstop.

## Set up

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Git](https://git-scm.com/downloads). uv gets the right Python version if you don't have it.

2. Add the server to your app.

   **Claude Code**

   ```
   claude mcp add --scope user unstop -- uvx --from git+https://github.com/balaram753/unstop_mcp unstop-mcp
   ```

   **Claude Desktop:** open Settings > Developer > Edit Config and add this. Other MCP apps use a similar format.

   ```json
   {
     "mcpServers": {
       "unstop": {
         "command": "uvx",
         "args": ["--from", "git+https://github.com/balaram753/unstop_mcp", "unstop-mcp"]
       }
     }
   }
   ```

3. Start a new session, or restart Claude Desktop, and ask: *"Which AI hackathons on Unstop close this week?"*

The first start downloads the server, so it can take a little longer. If the app gives up waiting, run `uvx --from git+https://github.com/balaram753/unstop_mcp unstop-mcp` once in a terminal, stop it with Ctrl+C when it goes quiet, and try again.

## What you can ask

| Ask | Tool |
|---|---|
| "Find online cybersecurity hackathons" | `search_opportunities` |
| "Python internships in Bangalore" | `search_opportunities` |
| "Who can enter this one?" (with an Unstop link) | `get_opportunity` |
| "What closes in the next 3 days?" | `closing_soon` |
| "What on Unstop suits me?" | `match_me` |

## Get personal matches

Tell Claude: *"Set up my Unstop match profile"* and give it your course, skills and interests. In an app that can't write files, such as a plain chat, create the file yourself.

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
- **Prizes are the organiser's own figures** and can include credits or goods. Entry fees have no currency because the data gives none.
- **It can break.** It uses the undocumented public endpoints behind Unstop's own pages, which can change without notice.
- **Be considerate.** The server makes at most two requests at a time and keeps listings for 30 minutes. Please keep those limits if you change it.
- **Terms.** On 2026-12-29, `robots.txt` allowed `/api/public/`, and a keyword check of [Unstop's terms](https://unstop.com/legal/terms-of-use) found no clause on scraping or automated access. The terms say users must be 18 or over. This is not legal advice, so read them yourself.

## Update or remove

```
uvx --refresh --from git+https://github.com/balaram753/unstop_mcp unstop-mcp
claude mcp remove unstop -s user
```

The first line fetches the latest version. Stop it with Ctrl+C once it goes quiet.

## Develop

```
git clone https://github.com/balaram753/unstop_mcp
cd unstop_mcp
uv run pytest
```

Issues and pull requests are welcome.

## License

[MIT](LICENSE)
