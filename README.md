# minecraft-access

Who may join the Minecraft server of raoulrondinella.dev, and the web pages around it:
https://minecraft.raoulrondinella.dev

Players sign in with the single sign-on of raoulrondinella.dev (Zitadel, OpenID Connect with PKCE), link their
Minecraft names to their account and wait for an approver to say yes. The Velocity plugin `minecraft-gate` asks this
app who may join, reports the state of the worlds and runs the commands of the admin panel.

- Pages in English with an Italian translation, made for phones, light and dark theme: how to join, the worlds with
  their state (online, asleep, waking up in ~40 s), "My Minecraft accounts", rules, privacy, FAQ.
- Panel for the admin: summary and alarms, requests, people and names (suspend, unlink, reset the game password with
  a link, merge two people, operator yes or no, reserved names), worlds (wake up, sleep, back up now), who is online
  (kick, ban), security (refused logins, bursts, Home Assistant alarm), log, approvers.
- Approvers (added by the admin with their e-mail) see the requests and who is online, nothing else. Every request goes
  to all of them by mail with links that work only for them; the first one who decides closes it, the others get
  "already approved by X".

Stack: Python 3.13, Flask, gunicorn, psycopg 3, bcrypt; Postgres with Flyway migrations. No JavaScript framework:
three small scripts (copy buttons, theme switch, confirmations), the pages work without them.

## How joining works

1. The player joins `raoulrondinella.dev` (default port 25565; any other `*.raoulrondinella.dev` name leads to the same
   place: the proxy ignores the name) and lands in a waiting room.
   The plugin signs a link (below, "Game link") and shows it in the chat.
2. The link opens `/c/<token>`: the player signs in (or creates an account: "Create an account" uses the Zitadel
   organisation where sign-up is open) and confirms "link <name> to your account". Offline players choose a game
   password here; it is stored only as a BCrypt hash, in the format LibreLogin reads. People the approvers don't know
   yet get a "who are you?" line.
3. The request goes by mail to every approver. Names of the old crowd are reserved: linking one is a *claim* that an
   approver confirms (same name, same offline UUID: inventory and builds are still there).
4. On approval the name becomes active, the plugin gets it at its next poll (with the hash) and a `lobby` command moves
   the player from the waiting room to the lobby. The player also gets an e-mail.

From the site, "Add a name" only explains the same path: join the server with that name and click the link.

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
| `MC_HA_WEBHOOK_BASE`, `MC_HA_WEBHOOK_ID` | Home Assistant webhook for alarms and new requests; empty id = off |
| `MC_SERVER_ADDRESS` | address shown on the pages, default `raoulrondinella.dev` (port 25565, never written) |
| `MC_ENV_LABEL` | non-empty = a "test environment" banner on every page (develop) |
| `MC_PLUGIN_PORT`, `MC_PLUGIN_NETS` | port of the plugin API (8081) and the networks it accepts (private ranges) |
| `MC_BURST_THRESHOLD`, `MC_SESSION_HOURS` | refused logins in 10 minutes that make a burst (10); session length (12 h) |

The four keys must be different. The app refuses to start with short or equal keys, without issuer or client id, or
with a non-https issuer.

Zitadel app: web application, authorization code with PKCE, redirect `<base>/auth/callback`, post-logout redirect
`<base>/`. The app reads `sub`, `email`, `email_verified` and `name` from userinfo and refuses unverified e-mails.

## Security

- Cookies `__Host-` (Secure, HttpOnly, SameSite=Lax, path `/`), signed with `MC_SESSION_KEY`; sessions in Postgres
  (only the SHA-256 of the token), 12 hours, deleted at sign-out (which also ends the Zitadel session).
- CSRF token on every form, `Origin` checked; strict CSP (no inline scripts or styles), `frame-ancestors 'none'`,
  `nosniff`, `no-referrer`, COOP/CORP, `no-store` on pages.
- Limits per address in memory (sign-in, links, forms), on top of the ones of the reverse proxy.
- No personal data in the logs: no access log, no addresses, no e-mails, no tokens. Refused logins keep a keyed
  fingerprint of the address, never the address. Game passwords never leave the request that sets them, except as a
  BCrypt hash.
- Links by mail (decisions, password reset) are signed, short-lived and need a sign-in plus a confirmation by POST:
  mail scanners that open links decide nothing.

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
- `operator`: give or take operator status.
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
not there has left); `world` `null` = waiting room or lobby. Answer `{"ok": true}`. Send it every 30 seconds: after 3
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

Then `POST /commands/<id>` with `{"result": "done"}` or `{"result": "failed", "message": "short reason"}` (500
characters at most, shown in the panel). A player who is not online is `done` for `lobby` and `kick`.

### Refused logins: `POST /refused`

```json
{"attempts": [{"name": "Friend_1", "reason": "wrong_password", "ip": "203.0.113.9"}]}
```

`reason`: lowercase letters, digits and `_` (e.g. `wrong_password`, `not_approved`, `suspended`,
`premium_name_offline`, `too_many_attempts`). The address is turned into a keyed fingerprint at once and never
stored. Up to 200 per call. 10 refusals in 10 minutes from the same source or for the same name are a burst: alarm to
Home Assistant (at most once every 30 minutes).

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
Flyway, then `tests/a11y` (axe-core with Playwright on every page, light and dark, phone and desktop, English and
Italian, no horizontal scroll; screenshots as an artifact).

## Deploy

Images on GitHub Container Registry, built on every push to `main`: `ghcr.io/rr2000/minecraft-access` (the app:
pages on 8080, plugin API on 8081) and `ghcr.io/rr2000/minecraft-access-migrations` (Flyway, `migrate` before the app
starts). The stack, the database and the secrets live in the homelab repository.
