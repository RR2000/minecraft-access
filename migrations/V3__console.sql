-- Console of the admin panel: what the plugin reports (server logs of the proxy and the worlds, chat, joins and
-- leaves) and what the admin sends. Kept 3 days at most (housekeeping), never an IP address: the app replaces every
-- address with a keyed fingerprint before the line is written.
CREATE TABLE console_lines (
    id              bigserial PRIMARY KEY,
    at              timestamptz NOT NULL,                           -- when it happened (the log's own timestamp)
    received_at     timestamptz NOT NULL DEFAULT now(),
    source          text NOT NULL CHECK (source ~ '^[a-z0-9_-]{1,32}$'),   -- 'proxy', 'lobby' or a world
    kind            text NOT NULL CHECK (kind IN ('log', 'chat', 'join', 'leave', 'switch', 'say', 'command', 'result')),
    level           text NOT NULL DEFAULT 'info' CHECK (level IN ('info', 'warn', 'error')),
    name            text,                                           -- Minecraft name (chat, join, leave, switch)
    text            text NOT NULL CHECK (length(text) <= 2000),
    person_id       bigint REFERENCES people (id) ON DELETE SET NULL   -- the admin, for 'say' and 'command' lines
);
CREATE INDEX console_lines_at ON console_lines (at);

-- Two more kinds of panel command: a message in the game ('say') and a console command to a world ('console').
ALTER TABLE commands DROP CONSTRAINT commands_kind_check;
ALTER TABLE commands ADD CONSTRAINT commands_kind_check
    CHECK (kind IN ('wake', 'sleep', 'backup', 'kick', 'lobby', 'say', 'console'));
