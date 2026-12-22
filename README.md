# minecraft-access

Who may join the Minecraft server of raoulrondinella.dev, and the web pages around it:
https://minecraft.raoulrondinella.dev

Players sign in with the single sign-on of raoulrondinella.dev (Zitadel, OpenID Connect with PKCE), link their
Minecraft names to their account and wait for an approver to say yes. The Velocity plugin `minecraft-gate` asks this
app who may join, reports the state of the worlds and runs the commands of the admin panel.

- Pages in English with an Italian translation, made for phones, light and dark theme. The home page is enough on
  its own, without signing in: the address `raoulrondinella.dev` with a copy button, the state of the lobby and of
  each world (online, asleep, waking up in ~40 s; players only as a number), how to join step by step, sign-in and
  "Create an account". Then "My Minecraft accounts", rules, privacy, FAQ.
- Panel for the admin: summary and alarms, requests, people and names (suspend, unlink, reset the game password with
  a link, merge two people, operator yes or no, reserved names), worlds (wake up, sleep, back up now), who is online
  (kick, ban), security (refused logins, bursts, Home Assistant alarm), console, versions, log, approvers.
- Console (admin only, never approvers): the live log of the proxy and of every world, the chat, joins, leaves and
  moves between servers, with filters (source, chat or logs, level), search, pause and "follow new lines", times in
  Europe/Rome. From the same page the admin sends a message to everyone, to one world or privately to one player
  (shown in the game as **[Admin]**), and runs console commands on a running world (RCON through the plugin; every
  command is recorded in the log with who ran it; `stop`, `op`, `deop`, `whitelist`, `save-off`, `save-on`, `reload`
  and a few more are refused, the panel and the plugin own them). Lines are kept 3 days (at most 200,000), every IP
  address becomes an `ip-<8 hex>` fingerprint before it is written, the words of private messages (`/msg`, `/tell`,
  `/r`...) and the arguments of password commands (`/login`...) are hidden. The page updates every 2 seconds (short
  polling: the app runs one gunicorn worker with a few threads, long-lived connections would hold them).
- Versions (admin only, read only): can players with the newest Minecraft Java release join (does the pinned
  ViaVersion accept it, and if not since when and which ViaVersion would) and with the newest Bedrock release (does
  the installed Geyser accept it); newest Java snapshot, Bedrock preview, stable and newest Paper; per world the
  configured version, its channel (latest stable or pinned, with the reason), the version the plugin reports and the
  one that last saved it. The data comes from one JSON file written every hour by ferraglia
  (`tools/minecraft_versions.py`) and mounted read only (`MC_VERSIONS_FILE`): the app calls nothing on the internet
  and changes nothing; versions are changed in ferraglia.
- Approvers (added by the admin with their e-mail) see the requests and who is online, nothing else. Every request goes
  to all of them by mail with links that work only for them; the first one who decides closes it, the others get
  "already approved by X".

Stack: Python 3.13, Flask, gunicorn, psycopg 3, bcrypt; Postgres with Flyway migrations. No JavaScript framework:
three small scripts (copy buttons, theme switch, confirmations), the pages work without them.

## How joining works

For the player, step by step (the home page says the same, in English and Italian):

1. **Add the server.** Minecraft Java Edition > *Multiplayer* > *Add Server*, address `raoulrondinella.dev` (default
   port; any other `*.raoulrondinella.dev` name leads to the same place: the proxy ignores the name).
2. **Waiting room and link.** The first time you land in a waiting room. The chat shows *Click here to request
   access*: a link signed by the plugin (below, "Game link"), valid 15 minutes, a new one at every join. Click it, or
   copy it into a phone's browser. Bedrock players (Geyser + Floodgate, names like `.Gamertag`) cannot click links:
   they get a code of 8 characters (`K7M2-QX4P`) to type on `/code`, which opens the same page.
3. **Sign in or create an account.** The link opens `/c/<token>`. Sign in with the single sign-on of
   raoulrondinella.dev, or create an account ("Create an account" uses the Zitadel organisation where sign-up is
   open). Either button, the one in the header too: after the sign-in you are back on the link.
4. **Confirm.** Press *Link &lt;name&gt;*. Offline players choose a game password here (stored only as a BCrypt hash, in
   the format LibreLogin reads); people the approvers don't know yet get a "who are you?" line. The page says
   *Request sent: go back to Minecraft and wait*, and within ~10 seconds the chat says *Request sent, waiting for
   approval*.
5. **Wait: you get in by yourself.** An approver says yes (panel or mail). The name becomes active, the plugin gets it
   at its next poll (with the hash) and a `lobby` command moves the player from the waiting room to the lobby
   (offline: "type /login"). The admin's own names (`MC_ADMIN_EMAILS`) need nobody: active at once.
6. **If you leave first.** The waiting room keeps a player 5 minutes; the disconnect says the request is waiting.
   The request stays: join again once it is approved (*My Minecraft accounts* shows it).

Mails go out only where SMTP is configured (prod): every approver gets one per request (with links that work only
for them), the player gets one when the request is approved or refused. Without SMTP (develop) the pages promise no
mail and point to *My Minecraft accounts*; approvers see a "Requests waiting for approval: N" bar on every page and
the panel. Names of the old crowd are reserved: linking one is a *claim* that an approver confirms (same name, same
offline UUID: inventory and builds are still there).

Reserving names (panel, *People* > *Reserve names*, or the command below) says their account type: original
(Microsoft) or offline. The plugin keeps an offline reserved name offline in LibreLogin before anyone joins with it,
so an old friend without a Microsoft account is never asked for one even if a Microsoft account with the same name
exists. Original and offline names are reserved separately; a reserved name nobody has claimed yet can be reserved
again with the other type. The same from the host, inside the app container:

```
docker exec <container of minecraft_web> flask --app minecraft_access.wsgi reserve-names [--premium] [--operator] NAME...
```

`--operator` marks the name as operator for when the admin claims it (the admin's own claims are active at once);
anyone else's claim drops it.

From the site, "Add a name" only explains the same path: join the server with that name and click the link.

### Bedrock and Java as one player

A person who owns an active Bedrock name (`.Gamertag`) and an active Java name (original or offline) can link them
in *My Minecraft accounts*: from the next join from Bedrock, the Bedrock player enters the worlds **as the Java name,
with its UUID** (the CRACKED one the worlds use): the same inventory, position, experience and operator status as on
Java. A page says what happens before anything changes, and the link can be undone ("Separate") at any time.

- **Who may link what.** Both names must belong to the person and be active (approved: no new name, no new access,
  so no new approval and no new name check); a reserved name belongs to nobody yet. One Bedrock name per Java name and
  the other way round. The database refuses any other link, whatever writes it (trigger `names_link_check`); a name
  that changes owner (unlink in the panel, merge of two people) loses its link.
- **Only that Xbox account.** The plugin reports the Floodgate UUID of every Bedrock player online (`bedrock_id` in
  `POST /status`); the app keeps the first one it sees for each Bedrock name. A Bedrock name is linkable only once it
  has been seen online, and the plugin applies a link only to that Xbox account: a gamertag given up and later taken
  by somebody else is not the linked player.
- **The Bedrock progress.** What the `.Gamertag` player had in the worlds (its own UUID, Floodgate's) is not moved,
  merged or deleted: it stays in the world files, unused while the link holds, and comes back after "Separate".
- **The Java side does not change.** An offline Java name keeps its game password and LibreLogin still asks for it on
  Java; from Bedrock the Xbox sign-in (Geyser + Floodgate) is enough. One place at a time: while the name plays from
  Java a join from Bedrock is refused, and the other way round (Velocity refuses a second connection of the same
  player). How the plugin applies the link: its README, "Bedrock and Java as one player".
- The panel shows the link on the person's page and can separate it; the log has `bedrock_linked` and
  `bedrock_unlinked`.

### World settings

The players of a world look after it (#15, decided by Raoul on 21/12/2026). In the panel (*Worlds*) the admin names
the **owners** of each world: none by default, any number of people. Owners see a *Settings* page for their worlds
(`/worlds/<world>/settings`, linked from *My Minecraft accounts*); the admin sees it for every world.

- **What.** Only the settings ferraglia allows (its whitelist, `stacks/minecraft/world-settings.json`, 56 since
  21/12/2026): difficulty, flying allowed, spawn protection; the game rules of Minecraft 26.x that cannot hurt the
  server (players, mobs, world and blocks; numbers within bounds, e.g. random tick speed 0-10); Paper's exploits
  (piston duplication, breaking bedrock and other permanent blocks, headless pistons, End portal and tripwire
  duplication), each with a warning; the Minecraft version (not for Skyblock, where BentoBox decides). Plugins,
  memory, pinned versions, view distance, max players, gamemode, command blocks and security stay with the admin
  (ferraglia's README, "World settings"). The page shows exactly the settings the file lists for the world, in plain
  words, grouped (*Gameplay*, *Players*, *Mobs*, *World and blocks*, *Redstone and exploits*, *Version*; one folding
  section each, a list of the groups on top, `?open=all` opens all of them), each with its default. Settings of a type
  the app does not know are skipped; a group it does not know shows under *Other*, a setting without texts with its
  name: ferraglia can add settings before the app has words for them.
- **The world's own value.** A setting nobody changed from the page is `null` in ferraglia's file: the world keeps
  what it has, ferraglia writes nothing. The page shows it as *World's own*, with the value read from the world's files
  on prod (`live`) or the default.
- **Locks.** The admin can lock any setting of any world: owners still see it, only the admin changes it; a change of
  an owner still waiting is withdrawn.
- **One save, then the choice** (Raoul, 22/12/2026: "change a few settings, one save, choose to restart"). The page
  is one form: every setting the owner may change, one save at the bottom with two buttons, *Save and restart the
  world now* and *Save, apply at the next restart*. Only the fields the user really changed count (each field carries
  the value it had when the page was drawn: two owners editing at once never undo each other); a changed field is a
  row of `world_setting_changes` (`pending`, one per world and setting: a new one replaces it), a field set back to the
  value of now withdraws the one waiting; locked settings are ignored for owners. On the test site (develop) a single
  *Save*: changes are only checked.
- **State of the world**, on top of the page, with the time: *Active* (every saved setting is in the world),
  *Waiting* (saved, not in the world yet: they apply at its next restart), *Waiting for the next restart*, *Applying*
  (the world is restarting, back in a few minutes), *Could not apply* (the last restart failed, with the reason; the
  changes keep waiting). Whenever changes are waiting and the world is not already restarting, a **Restart now**
  button (owners and admin): for who chose "at the next restart" and changed their mind. An open restart without an
  answer for 20 minutes is closed as failed ("no answer from the game server").
- **How a restart works.** The app never touches the game: it keeps a row of `world_restarts` (mode `now` or `next`;
  `requested`, `waiting`, `applying`, `done`, `failed`, `cancelled` when a newer one replaces it before it started)
  and queues the plugin command `settings_restart` (`world`, `mode`, `restart` = the row's id). minecraft-gate (1.9.0)
  puts the world on hold: with `now` whoever is in it goes back to the lobby with a generic explanation ("this world
  is restarting to apply new settings"), anybody who tries to join gets the same and the join does not wake the world;
  then it hands the request to the settings agent of ferraglia on prod, which within seconds stops the world, writes
  the new settings, brings it back and answers through `flask world-settings report` (below). With `next` nobody is
  kicked: the agent applies them as soon as the world sleeps (at once if it is asleep) and answers `waiting` meanwhile.
  A `failed` result of the command (an older gate) closes the restart as failed with the plugin's message.
- **Git is still the truth.** A change the agent put in the world is `applied` (in the world, not in ferraglia's
  repository yet). The workflow `minecraft-world-settings` of ferraglia (scheduled, on the home runner, through the
  maintenance key) still asks for the changes (`flask world-settings pending`: JSON with worlds, settings, values and
  `status` `pending` or `applied`, never people), checks them against the whitelist, commits them on main and answers
  `committed` (with the commit), `rejected` (with the reason), or `checked` on develop, the test site, where nothing
  is applied.
- **Host commands.** `flask world-settings report` reads JSON on stdin: `{"test", "commit", "results": [{"id",
  "result", "reason"}], "restart": {"id", "state", "message"}}`. `result`: `applied` (pending -> applied), `committed`
  or `unchanged` (pending, applied or withdrawn -> committed: git is the truth), `checked` (pending only), `rejected`
  (pending or applied). `restart` (optional): `waiting`, `applying`, `done` or `failed` with a message (300
  characters at most), only for a restart still open. It prints `WORLD_SETTINGS applied=.. committed=.. checked=..
  rejected=.. ignored=.. [restart=<state>|ignored]`.
- **What the page shows.** ferraglia also writes `world-settings.json` next to `versions.json` (read-only mount): the
  value of every setting, what each world got at its last start, and `game: false` on develop (the agent writes it
  again after every restart). Each setting says, in words and in colour, whether the world has it (*In the world*,
  also an `applied` change newer than the file), is saved for the next restart (*Saved*, *At the next restart*), or
  is on the test site; plus the lock. Below, the last restarts (when, who, now or next, how it went) and the history
  of the changes (who asked what, when, and what ferraglia did).
- **Raoul hears of it.** Home Assistant (`MC_HA_WEBHOOK_*`, tag `minecraft-world-settings`): one notification per
  save of an owner (every change and the choice), a change ferraglia refused, a restart that failed. The log has
  `world_owner_added`, `world_owner_removed`, `world_setting_requested`, `world_setting_withdrawn`,
  `world_setting_lock`, `world_setting_unlock`, the answers of ferraglia (`world_setting_applied`, `_committed`,
  `_checked`, `_rejected`) and the restarts (`world_restart_requested`, `_waiting`, `_applying`, `_done`, `_failed`).
- Merging two people moves the worlds, the changes and the restarts too. The home page reads the difficulty of each world from the
  same file.
- **Owners from the host.** `flask world-settings owner find|add <world>` with the person on stdin (a word of the name
  or the start of a Minecraft name, any case): `find` lists who matches (names, Minecraft names, whether they played on
  the world lately), `add` makes the person an owner only when exactly one person matches, otherwise nothing changes.
  ferraglia runs it as the maintenance command `minecraft-world-owner` (the person as a workflow input, never on a
  command line). Names only in the output, never e-mails.

## Configuration

| variable | what |
|---|---|
| `MC_BASE_URL` | public address, e.g. `https://minecraft.raoulrondinella.dev` (the OIDC redirect is `<base>/auth/callback`) |
| `MC_OIDC_ISSUER` | Zitadel, e.g. `https://auth.raoulrondinella.dev` |
| `MC_OIDC_CLIENT_ID`, `MC_OIDC_CLIENT_SECRET` | the app in Zitadel; with an empty secret the client is public (PKCE only) |
| `MC_OIDC_SIGNUP_ORG_ID` | id of the organisation used by "Create an account" (scope `urn:zitadel:iam:org:id:<id>`, `prompt=create`) |
| `MC_SESSION_KEY` | signs the cookies; 32+ characters |
| `MC_SIGNING_KEY` | signs the links sent by mail (decisions, password resets) and the fingerprints of refused addresses; 32+ characters |
| `MC_LINK_KEY` | HMAC key of the game links, shared with the plugin; 32+ characters |
| `MC_PLUGIN_TOKEN` | bearer token of the plugin API; 32+ characters |
| `MC_ADMIN_EMAILS` | e-mails that are admin at their first sign-in (default `raoul@raoulrondinella.dev`) |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Postgres (`minecraft` by default) |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD` | mail (Brevo, STARTTLS); empty password = no mail |
| `MC_MAIL_FROM`, `MC_MAIL_FROM_NAME` | sender, default `noreply@raoulrondinella.dev`, "Minecraft · raoulrondinella.dev" |
| `MC_HA_WEBHOOK_BASE`, `MC_HA_WEBHOOK_ID` | Home Assistant webhook for alarms and new requests: base address (e.g. `http://<home-assistant>:8123/api/webhook/`, no default) and id; empty id = off, an id without the base refuses to start |
| `MC_API_CLIENT_ID`, `MC_API_CLIENT_SECRET`, `MC_API_PROJECT_ID` | API access with Zitadel tokens (below, "API"): the API application of the app (ferraglia's deploy passes them from the file of its auth config); empty = off, every token gets 401 |
| `MC_ZITADEL_TOKEN` | token of a machine user that may only read users in Zitadel: the names of the people follow Zitadel (below, "Names follow the login"); empty = a name changes only at that person's next sign-in |
| `MC_ZITADEL_API`, `MC_NAME_SYNC_MINUTES` | Zitadel address for that (default: the issuer) and how often the names are read again (15) |
| `MC_NAME_CHECK_URL` | the shared check of offensive names, e.g. `http://auth_name-check:8080` (below, "Offensive names"); empty = no check |
| `MC_SERVER_ADDRESS` | address shown on the pages, default `raoulrondinella.dev` (port 25565, never written) |
| `MC_VERSIONS_FILE` | file of the versions page and of the home page version line, written by ferraglia (default `/versions/versions.json`); missing = "no data yet" on the versions page, the plugin's version alone on the home page |
| `MC_WORLD_SETTINGS_FILE` | file of the world settings, written by ferraglia next to the versions (default `/versions/world-settings.json`); missing = "not available yet" on the Settings pages (below, "World settings") |
| `MC_ENV_LABEL` | non-empty = a "test environment" banner on every page (develop) |
| `MC_PLUGIN_PORT`, `MC_PLUGIN_NETS` | port of the plugin API (8081) and the networks it accepts (private ranges) |
| `MC_BURST_THRESHOLD`, `MC_SESSION_HOURS` | refused logins in 10 minutes that make a burst (10); session length (12 h) |

The four keys must be different. The app refuses to start with short or equal keys, without issuer or client id, or
with a non-https issuer, or with a Home Assistant webhook id but no base address.

Zitadel app: web application, authorization code with PKCE, redirect `<base>/auth/callback`, post-logout redirect
`<base>/`. The app reads `sub`, `email`, `email_verified` and `name` from userinfo and refuses unverified e-mails.

### Names follow the login

Zitadel is the only source of a person's name: the app never lets anyone edit it. The name is read at every sign-in
and, with `MC_ZITADEL_TOKEN`, every `MC_NAME_SYNC_MINUTES` for all the known people (Zitadel user API v2, `POST
/v2/users` with the subjects, which are the Zitadel user ids): a name changed in Zitadel (by the person or by an
admin) reaches the panel within minutes, without a new sign-in. The panel has "Read the name from the login now" on a
person and "Read all names from the login now" on *People*; from the host:
`flask --app minecraft_access.wsgi sync-names`. A person Zitadel no longer knows (or the machine user may not read)
keeps the last name. The name is stored only in `people.name`: requests, the log and the pages join it, so they show
the current one; mails already sent keep the name they had. The log records that a name changed, never the name.

The token belongs to a machine user that may only read users (the homelab creates it and hands it to the app; the
organisations it may read are the ones whose people sign in here).

### Offensive names

A new Minecraft name (a name the admin did not reserve) is sent to a shared check before the form: the name-check
service of the single sign-on stack, which also stops offensive names at registration and profile changes in Zitadel.
`POST <MC_NAME_CHECK_URL>/check` with `{"names": ["..."]}` answers `{"allowed": true|false}`. If it refuses, the page
says *This name is not allowed* and nothing is stored; if it does not answer, the page says to try again in a few
minutes and nothing is stored either (fail-closed: the check runs next to the sign-in the player has just used, so it
is down only when signing in is down too). The word list is private and never in this repository: the tests use a
fake check that refuses a fake word. `flask --app minecraft_access.wsgi check-names` (read only) counts the names in
the database that the check refuses today and prints their row ids, never the names.

## Security

- Cookies `__Host-` (Secure, HttpOnly, SameSite=Lax, path `/`), signed with `MC_SESSION_KEY`; sessions in Postgres
  (only the SHA-256 of the token), 12 hours, deleted at sign-out (which also ends the Zitadel session).
- CSRF token on every form, `Origin` checked (a foreign one or `null` is refused); strict CSP (no inline scripts or
  styles), `frame-ancestors 'none'`, `nosniff`, COOP/CORP, `no-store` on pages. `Referrer-Policy: same-origin`, not
  `no-referrer`: with `no-referrer` browsers send `Origin: null` on the site's own form POSTs and every form would be
  refused (it happened on develop; `tests/a11y/flow.mjs` catches it).
- Limits per address in memory (sign-in, links, forms), on top of the ones of the reverse proxy.
- No personal data in the logs: no access log, no addresses, no e-mails, no tokens. Refused logins keep a keyed
  fingerprint of the address, never the address. The console's lines too: every address in them becomes the same
  kind of fingerprint before they are written, and they are deleted after 3 days. The app has no Docker access: the
  plugin reads the container logs (read only, through its socket-proxy) and sends them. Game passwords never leave
  the request that sets them, except as a BCrypt hash.
- Links by mail (decisions, password reset) are signed, short-lived and need a sign-in plus a confirmation by POST:
  mail scanners that open links decide nothing.

## API

For scripts, the Claude sessions and the assistant, without a browser: `/api/v1`, JSON, `Authorization: Bearer
<Zitadel token>` only (never the session cookie). The rules are those of ferraglia's `docs/api-access.md`, the same as
the other apps (`minecraft_access/api_token.py`, the code of chat-archive-backend):

- introspection with the API application of the app (`MC_API_CLIENT_*`), cached 60 s by the SHA-256 of the token;
  required: active, the issuer, the `api` project in `aud`, a role `api.read` or `api.write` (else 403 `API_NO_ROLE`);
  a bad, expired or revoked token, or Zitadel unreachable: 401 `unauthorized`;
- the person: `acts_for` of the token (the machine user `raoul-claude` acts for Raoul), else its subject, must be a
  person of the app (signed in once: else 403 `API_NO_ACCOUNT`) with the admin role (else 403 `API_NOT_ADMIN`);
- `api.read`: GET only (403 `API_READ_ONLY`); `api.write`: the actions below too.

| | |
|---|---|
| `GET /api/v1/status` | the worlds (state, players, version, difficulty, owners), the lobby, the version, how many are online |
| `GET /api/v1/online` | who is online, in which world, since when |
| `GET /api/v1/console[?after=&source=&show=chat\|logs&level=warn\|error&q=]` | the console's lines (chat, joins, logs; addresses already fingerprints), `last` for the next `after` |
| `GET /api/v1/worlds/<world>/settings` | its settings (value, state, change waiting, lock), the state of the world, its last restart |
| `GET /api/v1/commands/<id>` | how a queued message, wake, sleep or restart went (`done`, `status`, `result`) |
| `POST /api/v1/say` | `{"text", "target": "all"\|"world"\|"player", "world", "name"}`: a chat message to everyone, one world (or `lobby`) or an online player; 202 with the command id |
| `POST /api/v1/worlds/<world>/wake`, `/sleep` | wake the world or put it to sleep; 202 with the command id |
| `POST /api/v1/worlds/<world>/restart` | restart it now to apply the settings saved and not yet in it; 409 `f_ws_restart_nothing` or `f_ws_restart_busy` otherwise |

A refusal is a 400 or 409 with the text key as `error` and its English text as `message`. The same code as the pages
does the work, and every action is in the log with `via: api`. What only a signed-in person may do stays on the pages
(approving people, owners and approvers, names, passwords, bans and kicks, console commands, changing settings): a
Zitadel token on any page gets 403 `API_SESSION_ONLY`.

## Plugin API (contract for `minecraft-gate`)

Base URL: `http://<service>:8081/api/plugin` from the Docker overlay network `minecraft` (the stack service, e.g.
`minecraft_web`). Port 8081 is never published and never behind the reverse proxy. Every call:
`Authorization: Bearer <MC_PLUGIN_TOKEN>`. Anything wrong (other port, no or wrong token, proxy headers
`X-Real-IP`/`X-Forwarded-For`, source outside `MC_PLUGIN_NETS`) answers `404`. Bodies are JSON (`Content-Type:
application/json`). Errors: `400` bad body, `404` unknown id, `500` with `{"error": 500}`.

### Names: `GET /names?after=<version>`

Every change of a name gets a new, increasing `version`. Start with `after=0` (full list), keep the returned `version`
and ask for what changed after it. Names are never deleted: a name that loses access comes back with
`active: false`. If `more` is `true`, ask again at once (pages of 1000).

```json
{"version": 57, "more": false, "names": [
  {"name": "Friend_1", "premium": false, "uuid": "1b9c...-...", "status": "active", "active": true, "operator": false,
   "password": "$2a$10$N9qo8uLOickgx2ZMRZoMye...", "version": 57,
   "librelogin": {"algo": "BCrypt-2A", "salt": "N9qo8uLOickgx2ZMRZoMye", "hash": "10$IjZAgcfl7p92ldGxad68LJZdL17lhWy"}}
]}
```

- `status`: `reserved` (known name, not claimed yet), `requested` (waiting for approval), `active`, `rejected`,
  `suspended`. Only `active` may play; the others stay in the waiting room (the plugin can say "waiting for approval"
  for `requested` and "suspended" for `suspended`).
- `uuid`: the CRACKED UUID, `UUID.nameUUIDFromBytes(("OfflinePlayer:" + name).getBytes(UTF_8))`, also for premium
  names (it is what the worlds already use).
- `password`: only for active offline names, a raw BCrypt `$2a$10$...` hash; `null` otherwise. `librelogin` is the same
  hash split the way LibreLogin stores it (`CryptoUtil.convertFromBCryptRaw`: algo `BCrypt-2A`, `salt` = the 22
  characters, `hash` = `<cost>$<31 characters>`). Write it into LibreLogin when it changes (`version` moves); LibreLogin
  checks `/login` against it with its BCrypt-2A provider.
- `premium`: the account type. For a `reserved` name it is the type the admin gave at the reservation: `false` =
  offline, so the plugin creates the offline LibreLogin account before the join (otherwise LibreLogin, finding a
  Mojang account with the same name, would ask the offline player for it). After a claim it is the type of the client
  that claimed it.
- `operator`: give or take operator status.
- `bedrock_id`: Bedrock names only, Floodgate's UUID of the Xbox account behind the name (upper 64 bits zero, the
  XUID below) as the plugin first reported it online; `null` until then and for Java names.
- `linked`: Bedrock names only, `{"name": "<Java name>", "uuid": "<its CRACKED uuid>"}` when the person linked it to
  one of their Java names (section "Bedrock and Java as one player"), else `null`. A Bedrock join from the Xbox account
  `bedrock_id` plays as that Java name; linking and separating give the Bedrock name a new `version`.
- Names are unique without case, like LibreLogin and the whitelist.

Suggested polling: every 10 seconds.

### State: `POST /status`

```json
{"proxy": {"version": "3.4.0"},
 "worlds": [{"name": "sbambapuncs", "status": "online", "version": "26.3", "players": 2},
            {"name": "beirut", "status": "asleep"}],
 "online": [{"name": "Friend_1", "world": "sbambapuncs"}, {"name": "Newbie_1", "world": null}]}
```

`status` of a world: `online`, `asleep`, `starting` (waking up), `off`. `online` is the full list each time (who is
not there has left); `world` `null` = waiting room or lobby. A Bedrock player not linked to a Java name also has
`"bedrock_id": "<Floodgate UUID>"`: the app keeps the first one it sees for that `.Gamertag`. Answer `{"ok": true}`. Send it every 30 seconds: after 3
minutes of silence the pages show "status not available" and after 5 minutes the admin gets an alarm.

### Commands: `GET /commands`, `POST /commands/<id>`

`GET /commands` hands out up to 50 open commands and marks them taken; a taken command without a result comes back
after 2 minutes (plugin restarted). Poll every 3 seconds.

```json
{"commands": [{"id": 12, "kind": "lobby", "args": {"name": "Friend_1"}, "created_at": "2026-11-28T18:00:00+00:00"}]}
```

| `kind` | `args` | what to do |
|---|---|---|
| `lobby` | `name` | the name was just approved: if the player is in the waiting room, move them to the lobby (fetch `/names` first) |
| `kick` | `name`, `reason` (may be `null`) | disconnect the player (also after suspend, ban, unlink) |
| `wake` | `world` | start the world |
| `sleep` | `world` | stop the world (players go back to the lobby) |
| `backup` | `world` | back the world up now |
| `settings_restart` | `world`, `mode` (`now` or `next`), `restart` (id) | the world's new settings (Settings page): put the world on hold (`now`: players to the lobby with a generic explanation; joins refused without waking it) and hand the request to ferraglia's settings agent (minecraft-gate 1.9.0 and later; an older plugin answers `failed`) |

| `say` | `target` (`all`, `world`, `player`), `world` or `name`, `text` (plain text, 256 characters at most) | send the admin's message: to everyone, to the players of a world, or privately to one player (`failed` if not online). Not run if older than 2 minutes |
| `console` | `world`, `command` (without `/`, 200 characters at most) | run it through RCON on the world if it is running (`failed` otherwise), answer = the RCON output (500 characters). Not run if older than 2 minutes; the plugin refuses the same commands as the app |

Then `POST /commands/<id>` with `{"result": "done"}` or `{"result": "failed", "message": "short reason"}` (500
characters at most, shown in the panel). A player who is not online is `done` for `lobby` and `kick`.

### Console: `POST /console`

```json
{"lines": [{"source": "proxy", "kind": "log", "at": "2026-12-04T18:00:00.123456789Z",
            "text": "[18:00:00 INFO]: [connected player] Friend_1 (/203.0.113.9:51234) has connected"},
           {"source": "sbambapuncs", "kind": "chat", "at": "2026-12-04T18:00:01Z", "name": "Friend_1", "text": "hi"},
           {"source": "proxy", "kind": "join", "at": "2026-12-04T18:00:00Z", "name": "Friend_1"}]}
```

Up to 500 lines per call. `source`: `proxy`, a world, `lobby` or another Velocity server (`[a-z0-9_-]`). `kind`:
`log` (a line of a container log, as Docker gives it, the `[HH:MM:SS LEVEL]:` head included: the app reads the level
from it; an optional `level` `warn`/`error` for the plugin's own notes), `chat` (only players past the gate and the
login: never the waiting room or the login limbo), `join`, `leave`, `switch` (`source` = where the player went);
these four need `name`. `at`: the time of the line (Docker's timestamp for logs). Commands are never sent. The app
replaces every IP address with a keyed fingerprint, hides private messages and password arguments, drops Paper's own
copy of the chat (`<Name> text`, the plugin already sends it) and keeps the lines 3 days. Answer `{"ok": true,
"saved": n}`. Send every 2 seconds; keep the lines while the app does not answer.

### Refused logins: `POST /refused`

```json
{"attempts": [{"name": "Friend_1", "reason": "wrong_password", "ip": "203.0.113.9"}]}
```

`reason`: lowercase letters, digits and `_` (e.g. `wrong_password`, `not_approved`, `suspended`,
`premium_name_offline`, `too_many_attempts`). The address is turned into a keyed fingerprint at once and never
stored. Up to 200 per call. 10 refusals in 10 minutes from the same source or for the same name are a burst: alarm to
Home Assistant (at most once every 30 minutes).

### `POST /api/plugin/link-codes`

The code of a Bedrock player in the waiting room: `{"code": "K7M2QX4P", "token": "<token of their game link>"}`, or
`{"code": "...", "drop": true}` when they leave or get in. Code: 8 characters of `23456789ABCDEFGHJKMNPQRSTVWXYZ`
(no look-alikes); token: a valid link of a Bedrock name (`.` + 1 to 15 letters, digits or `_`), else 400. Kept as a
keyed hash, one per name, until the link expires and at most 10 minutes; the same code alive for another name: 409.
On `/code` it is used once and only redirects to `/c/<token>`; 10 tries per address and 120 in total every 10 minutes.

### Game link: `https://<base>/c/<token>`

Made by the plugin when a name that is not active joins, shown in the chat as a clickable link.

```
token   = "v1." + base64url(payload) + "." + base64url(HMAC-SHA256(MC_LINK_KEY, "v1." + base64url(payload)))
payload = {"n": "<name>", "p": 1 or 0 (premium, i.e. checked by Mojang), "u": "<CRACKED uuid>", "e": <unix expiry>,
           "r": "<random, e.g. 9 bytes in base64url>"}
```

base64url without padding, compact JSON. `e` at most 15 minutes ahead; `u` must be the CRACKED UUID of `n`. A link is
used once: give a new one at every join (`r` makes two links of the same second different; unknown keys are ignored).
Reference implementation: `minecraft_access/game.py`, `make_link_token`.

## Development

```bash
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
# a Postgres with an empty database; the tests apply migrations/ if the schema is missing
MC_TEST_DB_HOST=127.0.0.1 MC_TEST_DB_PORT=5432 MC_TEST_DB_USER=minecraft MC_TEST_DB_PASSWORD=minecraft \
  .venv/bin/python -m pytest
ruff check .
```

The tests run the real app against Postgres with a fake OpenID provider (`tests/fake_idp.py`). The CI also runs
Flyway, then `tests/a11y`: `flow.mjs`, the whole player flow in real browsers (Chromium and WebKit, over https with
a self-signed certificate: game link, sign-in from the header and from the page, back on the link, confirm with the
form, sign out, approval from the panel; every POST is a real form submission, so the Origin the browsers send is
tested), and `check.mjs` (axe-core on every page, light and dark, phone and desktop, English and Italian, no
horizontal scroll; screenshots as an artifact).

## Deploy

Images on GitHub Container Registry, built on every push to `main`: `ghcr.io/rr2000/minecraft-access` (the app:
pages on 8080, plugin API on 8081) and `ghcr.io/rr2000/minecraft-access-migrations` (Flyway, `migrate` before the app
starts). The stack, the database and the secrets live in the homelab repository.
