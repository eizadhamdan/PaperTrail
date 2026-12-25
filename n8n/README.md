# n8n setup

PaperTrail n8n integration uses the backend at `http://127.0.0.1:8000`.
No Docker setup is required.

## 1. Start PaperTrail

From the repository root, start the backend:

```powershell
cd C:\Codes\GenAI\PaperTrail\backend
.\.venv\Scripts\python.exe -m uvicorn papertrail.api:app --host 127.0.0.1 --port 8000
```

Keep this terminal running.

## 2. Install and start n8n

Avoid starting n8n with a one-off `npx n8n` install. On Windows, that can leave
n8n in npm's temporary cache without its SQLite driver. Install n8n and its
SQLite package in a dedicated directory outside the PaperTrail project:

```powershell
cd C:\Codes\GenAI\PaperTrail
$repo = (Get-Location).Path
$n8nDir = Join-Path $env:LOCALAPPDATA "PaperTrail\n8n"
New-Item -ItemType Directory -Force -Path $n8nDir | Out-Null
Set-Location $n8nDir
npm init -y
npm install n8n sqlite3
```

npm may report that install scripts were blocked. Approve and rebuild SQLite,
which n8n needs for its local database:

```powershell
npm install-scripts approve sqlite3
npm rebuild sqlite3
node -e "require('sqlite3'); console.log('SQLite driver loaded')"
```

Do not approve every listed package automatically. The other scripts are for
optional features or integrations; approve a package only if you intend to use
the feature that requires it.

After installation, run n8n from the same directory. In that terminal session,
load the values from the repository `.env` first:

```powershell
Set-Location C:\Codes\GenAI\PaperTrail
Get-Content .env | ForEach-Object {
  if ($_ -match '^\s*([^#][^=]*)=(.*)$') {
    [Environment]::SetEnvironmentVariable($matches[1].Trim(), $matches[2].Trim(), 'Process')
  }
}
Set-Location (Join-Path $env:LOCALAPPDATA "PaperTrail\n8n")
.\node_modules\.bin\n8n.cmd
```

Open `http://127.0.0.1:5678`.

Set `PAPERTRAIL_AUTOMATION_KEY`, `PAPERTRAIL_WEBHOOK_TOKEN`, and
`SLACK_CHANNEL_ID` in [.env](</C:/Codes/GenAI/PaperTrail/.env>) before exposing
n8n outside your computer.

## 3. Configure Slack

Create or open a Slack app and add these bot scopes:

- `app_mentions:read`
- `chat:write`
- `channels:history` for public channels
- `groups:history` for private channels

Install the app into your workspace. In n8n, create a Slack credential using
OAuth or a Slack bot token that starts with `xoxb-`.

Enable Socket Mode only if your n8n Slack Trigger setup uses it. Add the
`connections:write` app-level scope and an app-level token that starts with
`xapp-`.

Invite the bot to the channel using `/invite @PaperTrail` and assign the Slack
credential to every Slack node.

## 4. Import the existing workflows

In n8n, open **Workflows > Import from File** and import:

- `n8n/workflows/01-daily-ingest.json`
- `n8n/workflows/02-topic-digest.json`
- `n8n/workflows/03-event-inbox.json`

Workflow 02 and workflow 03 read the destination from
`SLACK_CHANNEL_ID` in the process environment.

For workflow 03, create a credential named `PaperTrail webhook token`:

- Header name: `X-PaperTrail-Token`
- Header value: the `PAPERTRAIL_WEBHOOK_TOKEN` value from `.env`

Assign that credential to the `PaperTrail event` webhook node.

Test workflows with **Execute workflow** first. Activate them only after tests
pass:

- Workflow 01 ingests OpenAlex papers at 06:00.
- Workflow 02 sends the daily watchlist digest at 08:00.
- Workflow 03 receives negative feedback, abstention, and ingest events.

## 5. Add Slack chatbot messages

Create a new n8n workflow with these nodes:

1. **Slack Trigger**
   - Select the Slack credential.
   - Trigger on an app mention.
   - Scope it to the channel or listen across allowed channels.

2. **Code**

```javascript
const event = $json.event || $json.body?.event || $json;
if (event.bot_id) return [];

const question = String(event.text || "")
  .replace(/<@[A-Z0-9]+>/gi, "")
  .trim();

if (!question) return [];

return [{
  json: {
    channel: event.channel,
    thread_ts: event.thread_ts || event.ts,
    question,
  },
}];
```

This node suppresses messages from bots and removes the bot mention.

3. **HTTP Request**
   - Method: `POST`
   - URL: `http://127.0.0.1:8000/api/automation/ask`
   - Headers:
     - `X-API-Key`: `{{$env.PAPERTRAIL_AUTOMATION_KEY}}`
     - `Content-Type`: `application/json`
   - Body:

```json
{
  "question": "={{ $json.question }}",
  "agent_mode": "router"
}
```

4. **Slack**
   - Operation: send a message
   - Channel: `={{ $('Code').item.json.channel }}`
   - Text: `={{ $json.answer }}`
   - Optional thread timestamp:
     `={{ $('Code').item.json.thread_ts }}`

Activate the workflow and send `@PaperTrail what is retrieval augmented generation?`
in the channel.

## Watchlist usage

Open the PaperTrail frontend and use the **WATCHLIST** section in the sidebar.
Add a research topic such as `graph neural networks`.

Workflow 02 will return only papers ingested after that topic was created and
will mark delivered papers as seen after acknowledging the digest.

The thumbs-up and thumbs-down controls on assistant messages send feedback to
the backend. A thumbs-down emits an event that workflow 03 can send to Slack.
