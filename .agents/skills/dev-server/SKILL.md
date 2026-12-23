---
name: dev-server
description: |
  Knowledge about starting, stopping, and connecting to the Gyrinx dev server. Load this skill when
  you need to start the dev server, guide browser use to the right URL, check if the server is
  running, or read dev server logs. Also useful when debugging port conflicts or server startup issues,
  and when an agent needs to create a one-click local login link for browser testing.
---

# Dev Server

The Gyrinx dev server is started with `scripts/dev.sh`. It handles per-worktree isolation automatically.

## Starting the Server

```bash
./scripts/dev.sh              # Normal startup (runserver + CSS watch)
./scripts/dev.sh --background # Agent preview; survives the launching tool call
./scripts/dev.sh --status     # State, owner, session identifier and ready URL
./scripts/dev.sh --stop       # Stop this worktree's managed server and watchers
./scripts/dev.sh --prune      # Clean abandoned managed servers across repo worktrees
./scripts/dev.sh --no-watch   # Skip npm watch (if CSS is already built)
./scripts/dev.sh --reset-db   # Drop and re-fork the worktree database, then start
```

This single command:

1. Ensures local Postgres is running
2. Creates/forks the database if needed
3. Runs pending migrations
4. Runs `npm install` if `node_modules` is missing or out of date (vs. `package*.json`)
5. Runs an **initial** `npm run css` build if `styles.css` is missing or stale
6. Starts `npm run watch` (rebuilds React and CSS when source files change)
7. Starts Django `runserver` inside a supervised process group
8. Logs to `./logs/runserver.log`, `./logs/npm-watch.log`, and `./logs/npm-css-build.log`

**Agent previews must use `--background`.** It returns once the detached
supervisor has registered; provisioning may still be running. Use `--status`
until the state is `running`, confirm `CSS ready:` and `CSS file:` in
`logs/dev-supervisor.log`, then share the printed URL. Do not keep the preview
inside a foreground tool session, and do not stop it just because your turn
has finished. Restart an expired preview with the same command.

The supervisor records the worktree, owner PID and process start time, available
session identifier, selected port and process-group member identities in
`logs/dev-server.json`. An exclusive
worktree lock prevents concurrent starts from creating duplicate servers.
Foreground `./scripts/dev.sh` uses the same supervisor and stops on Ctrl-C or
terminal hangup. Process birth times are read in UTC so Django's timezone
configuration cannot change their identity.
`--setup-only` remains synchronous and leaves no server behind.

`--stop` and `--status` apply to the current worktree. `--prune` checks managed
records across registered worktrees: it stops servers whose owner has exited
without a recent heartbeat, cleans verified orphan process groups, and removes stale records. It checks
process birth times before signalling, so PID reuse does not target an unrelated
process. Unmanaged servers started directly with `manage runserver` are outside
these lifecycle commands.

`--stop` fails if startup still holds the lock before publishing its record.
Wait for registration and retry; worktree database cleanup must not continue
until stop succeeds.

Surviving member identities allow cleanup after both the supervisor and group
leader exit. If a surviving group cannot be verified, stop and prune fail and
retain its record. Inspect that group before taking further action.

Without a compatible worktree interpreter, lifecycle commands use the pinned
Python through `uv run --no-project`, without syncing project dependencies.

Process inspection and port binding may require the shell tool's normal
approval flow outside a restricted sandbox. If process inspection is denied,
the command fails without signalling a process or removing its record. Rerun
with permission. Never use a
broad `pkill` to recover a worktree preview.

## Verifying CSS Is Built

**Always confirm CSS exists before relying on the dev server** — `npm run watch` (the watcher) only
rebuilds on file *changes*; it does no initial build, so a fresh worktree without an initial CSS
build will render unstyled pages.

`scripts/dev.sh` now guarantees this for you (steps 4–5 above) and prints a `CSS ready: <path>
(<bytes> bytes)` line plus a `CSS file:` row in the startup banner. Before using the server in a
browser (or otherwise treating it as ready), check that line appeared and that the file is
non-empty:

```bash
CSS=n23/core/static/core/css/styles.css
[ -s "$CSS" ] && echo "CSS OK ($(wc -c <"$CSS") bytes)" || echo "CSS MISSING — re-run scripts/dev.sh"
```

If CSS is missing or you see unstyled pages, the recovery is:

```bash
npm install              # only if node_modules is missing/stale
npm run css              # one-shot initial build
```

Do **not** rely on `npm run watch` alone to produce the first build — it won't.

## Port Assignment

- **Main worktree** (`/Users/tom/code/gyrinx/gyrinx`): always port **8000**
- **Child worktrees**: deterministic port derived from path, range **8100-9599**

The port is set via `DJANGO_PORT` environment variable, which is also auto-configured by the
session hook (`scripts/activate_venv_hook.sh`) for every Agent Bash invocation.
`scripts/dev.sh`, `.codex/run.sh` and the venv activate hook all read it through
`worktree_port`. Session and CSRF cookies are named `gyrinx_sessionid_<port>` and
`gyrinx_csrftoken_<port>`, so a server started on a different port will not see a
login link or screenshot minted for the hashed port.

Two worktrees can hash to the same port. When `./scripts/dev.sh` finds that port
taken by another process, it listens on the next free port and writes
`logs/dev-port`. Later commands see that file. Delete `logs/dev-port` to return
to the hashed port once it is free. If this worktree's own `runserver` is already
listening, `dev.sh` prints that URL and does not start a second server.

The port check connects to 127.0.0.1, reads the IPv4 listener table, and
binds 127.0.0.1 only. It does not open a socket on every interface.

When `bind` fails with EPERM or EACCES, `./scripts/dev.sh` keeps that port.
A Codex sandbox returns those errors when it cannot open ports, and `lsof`
shows no listener. If the server then fails to open the port, rerun
`./scripts/dev.sh` with permission to bind. Leave `logs/dev-port` unchanged:
another port stays blocked the same way.

## Finding the URL

The server URL is printed in the startup banner:

```
==========================================
  Gyrinx Dev Server
==========================================
  Worktree:  funny-kalam
  Database:  gyrinx_wt_a1b2c3d4
  URL:       http://localhost:8142
  Logs:      /path/to/worktree/logs/
  CSS watch: running (PID 12345)
==========================================
```

To get the URL without starting the server (e.g. to guide browser use):

```bash
source scripts/lib/worktree.sh
echo "http://localhost:$(worktree_port)"
```

## Checking if the Server is Running

```bash
# Check if Django is listening on the worktree port
source scripts/lib/worktree.sh
PORT=$(worktree_port)
lsof -i :$PORT -sTCP:LISTEN
```

## When the Server Restarts or Stops by Itself

`gyrinx/devserver/guard.py` runs inside every `runserver` started with
`settings_dev`, whether through `dev.sh` or `manage runserver`:

- Past 2,048 MB it restarts, on the same port, once requests in flight finish.
  With `--noreload` there is no autoreloader to start it again, so it stops
  instead. Set `GYRINX_DEV_MEMORY_LIMIT_MB` to change the limit, or `0` to turn
  it off.
- Ownership is captured before detaching and preserved through autoreloads.
  The PID and process start time must still match. Owner exit stops the server
  unless an agent in this worktree refreshed `logs/dev-heartbeat` in the last
  12 hours. Codex and Claude Code hooks do this on shell commands and edits,
  throttled to once per 15 minutes. No manual heartbeat is needed.
- Agent previews expire after 12 hours without requests or tool activity.
  Unowned servers default to 24 hours. Active requests finish before idle
  expiry and Django reloads preserve the timer under `dev.sh`.
  Set `GYRINX_DEV_IDLE_MINUTES` to override the default. Use `--keep-alive`
  (equivalent to setting the limit to `0`) for a requested extended preview.
  Neither option changes the owner exit check.

The supervisor stops the whole Django and frontend watcher process group on
owner exit without a recent heartbeat, explicit stop, worktree removal, or server exit. It escalates from
TERM to KILL after five seconds for descendants which do not stop. Worktree
cleanup runs `--stop` before removing databases; its dry run only shows status.

Each of these prints a line starting `Restarting the dev server:` or
`Stopping the dev server:`, with the reason. Under `./scripts/dev.sh` that line
is also in `logs/runserver.log`; a direct `manage runserver` prints it to the
terminal only. After a stop, run `./scripts/dev.sh` again. A server you start
yourself, outside an agent session, only restarts on memory.

## Log Files

All logs are in the `./logs/` directory (gitignored):

- `runserver.log` — Django runserver output
- `npm-watch.log` — CSS rebuild output

## Environment Variables

Three layers all export the same DB env vars:

- `dev.sh` — exports them in its own shell before launching runserver
- Agent SessionStart hook (`scripts/activate_venv_hook.sh`) — exports them
  into every Agent Bash invocation
- `.venv/bin/activate` hook (installed by `setup-local-postgres.sh`) — exports
  them when the user runs `source .venv/bin/activate` in any terminal

The vars:

- `DB_NAME` — worktree-specific database name
- `DJANGO_PORT` — worktree-specific port
- `DB_HOST=localhost`, `DB_PORT=5432`
- `DB_CONFIG` — local Postgres credentials (trust auth, current macOS user)

Together these mean `manage` and `pytest` automatically target the correct
database in any context.

**Re-source `.venv/bin/activate` after `cd`ing between worktrees** — the venv
hook computes the worktree from `git rev-parse --show-toplevel` at activation
time, not on every command, so the env vars stay pinned to whichever worktree
you activated from until you re-activate.

Symptom of missing env: `pytest` (or `manage`) fails with
`FATAL: role "postgres" does not exist`. That means `DB_CONFIG` isn't set and
`settings.py` defaulted to the production-style `user=postgres`. Fix by
re-activating the venv from the worktree root.

## Guiding browser use

When using a browser to access the dev server, use the URL from the startup banner or compute it:

```bash
source scripts/lib/worktree.sh
echo "http://localhost:$(worktree_port)"
```

The CSRF_TRUSTED_ORIGINS in `settings_dev.py` dynamically includes the worktree port, so
form submissions work correctly on any port.

## Capturing PR evidence

After exercising a meaningful UI change, load the `pr-screenshots` skill to choose
and attach useful review evidence. Browser tooling can save a capture directly;
for a named Django URL, `scripts/screenshot.py` uses this worktree's port and a
minted local staff session:

```bash
.codex/run.sh python scripts/screenshot.py core:campaign \
  --args <campaign-id> --after --output-dir screenshots/<task>
# N26 has no URL namespace: authoring-create, not n26:authoring-create
.codex/run.sh python scripts/screenshot.py authoring-create \
  --args pickable --after --output-dir screenshots/<task>
```

Keep captures under the gitignored `screenshots/` directory until the
`pr-screenshots` workflow uploads them to the pull request.

## Logging in for browser testing

Do **not** submit `/accounts/login/` from an agent session. The form always includes
reCAPTCHA v3 (`gyrinx.account_forms.LoginForm`). Computer-use cannot complete that
challenge, empty `RECAPTCHA_*` keys in `.env` do not skip it, and pytest only passes
because tests mock `django_recaptcha.fields.ReCaptchaField.validate`. Two more traps
sit behind a successful POST: `ACCOUNT_EMAIL_VERIFICATION = "mandatory"`, and
`manage ensuresuperuser` does not create a verified allauth `EmailAddress`.
`/admin/login/` redirects into the same allauth form.

Cloud Agent `.cursor/install.sh` runs `setupenv` but not `ensuresuperuser`, so there
may be no users in the database. Do not guess `tom` / `admin` / the password in `.env`.

Create a dedicated agent user and print a one-click link to the exact page:

```bash
manage agent_login_url /n26/gangs/
# Codex shells:
.codex/run.sh manage agent_login_url /n26/gangs/
```

The command ensures the user exists, gives it a verified local email, and prints
an encoded URL on the worktree port. Send that URL to the user instead of asking
them to log in or giving them a bare server URL. When followed, `/_debug/login/`
starts the session and redirects to the requested local path.

Use `agent` unless the task needs a distinct owner or dataset. Purpose-specific
accounts use the form `agent-<purpose>`:

```bash
manage agent_login_url '/n26/gangs/?state=draft' --username agent-campaign
```

If a name already belongs to an account that was not provisioned for agent use,
the command refuses to change it. Choose a purpose-specific variant instead.
Opening `/_debug/login/` for that name returns the same sentence as plain text
with status 400, instead of a generic invalid-login line.

Every agent account uses password `password`, is staff, and is not a superuser.
Never inspect, guess, set, or reset a pre-existing user's password, especially a
superuser's. Never use a person's account for agent-created local data.

This route and command work only with `DEBUG=True`; production gets a 404 or a
command error. Both reject usernames other than `agent` and `agent-<purpose>`,
and redirect targets are limited to the current host. `scripts/screenshot.py`
uses the same account setup, so browser links and automated captures agree.
