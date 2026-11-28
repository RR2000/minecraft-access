-- minecraft-access: who may join the Minecraft server of raoulrondinella.dev.
-- Applied by Flyway (image minecraft-access-migrations) before the app starts.

-- People: one Zitadel account (sub). The e-mail comes from Zitadel and is used for mails and to recognise approvers.
CREATE TABLE people (
    id              bigserial PRIMARY KEY,
    sub             text NOT NULL UNIQUE,
    email           text,
    email_verified  boolean NOT NULL DEFAULT false,
    name            text,                                   -- display name from Zitadel
    note            text,                                   -- "who are you?" line, editable by the admin
    lang            text NOT NULL DEFAULT 'en' CHECK (lang IN ('en', 'it')),
    created_at      timestamptz NOT NULL DEFAULT now(),
    last_login      timestamptz
);
CREATE INDEX people_email ON people (lower(email));

-- Minecraft names. A person can have several. Names are unique without case (LibreLogin and the whitelist compare
-- them that way). uuid is the CRACKED (offline) UUID computed from the name, the one the worlds already use.
-- Every change takes a new value from names_version: the plugin asks for "everything after version N".
CREATE SEQUENCE names_version;
CREATE TABLE names (
    id              bigserial PRIMARY KEY,
    name            text NOT NULL CHECK (name ~ '^[A-Za-z0-9_]{3,16}$'),
    premium         boolean NOT NULL DEFAULT false,
    uuid            uuid NOT NULL,
    status          text NOT NULL CHECK (status IN ('reserved', 'requested', 'active', 'rejected', 'suspended')),
    person_id       bigint REFERENCES people (id) ON DELETE SET NULL,
    password_hash   text CHECK (password_hash IS NULL OR password_hash ~ '^\$2a\$[0-9]{2}\$[./A-Za-z0-9]{53}$'),
    operator        boolean NOT NULL DEFAULT false,
    version         bigint NOT NULL DEFAULT nextval('names_version'),
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX names_name_lc ON names (lower(name));
CREATE INDEX names_person ON names (person_id);
CREATE INDEX names_version_idx ON names (version);

CREATE FUNCTION names_next_version() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    NEW.version := nextval('names_version');
    NEW.updated_at := now();
    RETURN NEW;
END $$;
CREATE TRIGGER names_version_trg BEFORE UPDATE ON names FOR EACH ROW EXECUTE FUNCTION names_next_version();

-- Approvers: added by the admin with an e-mail, bound to a person at their first sign-in with that (verified) e-mail.
CREATE TABLE approvers (
    id              bigserial PRIMARY KEY,
    email           text NOT NULL,
    person_id       bigint UNIQUE REFERENCES people (id) ON DELETE SET NULL,
    role            text NOT NULL CHECK (role IN ('admin', 'approver')),
    added_at        timestamptz NOT NULL DEFAULT now(),
    added_by        bigint REFERENCES people (id) ON DELETE SET NULL
);
CREATE UNIQUE INDEX approvers_email ON approvers (lower(email));

-- Requests: a person asks for a new name or claims a reserved one. One pending request per name.
CREATE TABLE requests (
    id              bigserial PRIMARY KEY,
    name_id         bigint NOT NULL REFERENCES names (id) ON DELETE CASCADE,
    person_id       bigint NOT NULL REFERENCES people (id) ON DELETE CASCADE,
    kind            text NOT NULL CHECK (kind IN ('new', 'claim')),
    message         text CHECK (length(message) <= 300),
    status          text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'rejected', 'cancelled')),
    created_at      timestamptz NOT NULL DEFAULT now(),
    decided_at      timestamptz,
    decided_by      bigint REFERENCES approvers (id) ON DELETE SET NULL
);
CREATE UNIQUE INDEX requests_one_pending ON requests (name_id) WHERE status = 'pending';
CREATE INDEX requests_status ON requests (status, created_at);

-- Log of what happened (who did what to which name). No IP addresses, no e-mails, no passwords.
CREATE TABLE events (
    id              bigserial PRIMARY KEY,
    at              timestamptz NOT NULL DEFAULT now(),
    kind            text NOT NULL,
    person_id       bigint REFERENCES people (id) ON DELETE SET NULL,
    name            text,
    details         jsonb NOT NULL DEFAULT '{}'
);
CREATE INDEX events_at ON events (at DESC);

-- Worlds, as the plugin reports them ('_proxy' is the proxy itself).
CREATE TABLE worlds (
    name            text PRIMARY KEY CHECK (name ~ '^[a-z0-9_-]{1,32}$'),
    status          text NOT NULL CHECK (status IN ('online', 'asleep', 'starting', 'off')),
    version         text,
    players         integer NOT NULL DEFAULT 0,
    updated_at      timestamptz NOT NULL DEFAULT now()
);

-- Who is online right now (replaced at every report of the plugin).
CREATE TABLE online (
    name            text PRIMARY KEY,
    world           text,
    since           timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);

-- Commands for the plugin. The plugin takes them and reports back.
CREATE TABLE commands (
    id              bigserial PRIMARY KEY,
    kind            text NOT NULL CHECK (kind IN ('wake', 'sleep', 'backup', 'kick', 'lobby')),
    args            jsonb NOT NULL DEFAULT '{}',
    status          text NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'taken', 'done', 'failed')),
    created_at      timestamptz NOT NULL DEFAULT now(),
    taken_at        timestamptz,
    closed_at       timestamptz,
    result          text CHECK (length(result) <= 500),
    person_id       bigint REFERENCES people (id) ON DELETE SET NULL
);
CREATE INDEX commands_open ON commands (status, id) WHERE status IN ('new', 'taken');

-- Refused logins reported by the plugin. "source" is a keyed fingerprint of the address, never the address itself.
CREATE TABLE refused_logins (
    id              bigserial PRIMARY KEY,
    at              timestamptz NOT NULL DEFAULT now(),
    name            text,
    reason          text NOT NULL,
    source          text
);
CREATE INDEX refused_logins_at ON refused_logins (at DESC);

-- Web sessions (the cookie holds the token, here only its SHA-256).
CREATE TABLE sessions (
    id              text PRIMARY KEY,
    person_id       bigint NOT NULL REFERENCES people (id) ON DELETE CASCADE,
    csrf            text NOT NULL,
    id_token        text,
    created_at      timestamptz NOT NULL DEFAULT now(),
    expires_at      timestamptz NOT NULL
);
CREATE INDEX sessions_expires ON sessions (expires_at);

-- Game links already used (SHA-256 of the token), until they expire: a link works once.
CREATE TABLE used_links (
    hash            text PRIMARY KEY,
    expires_at      timestamptz NOT NULL
);

-- Last time an alarm went to Home Assistant, per kind (no more than one every 30 minutes).
CREATE TABLE alarms (
    key             text PRIMARY KEY,
    last_sent       timestamptz NOT NULL
);
