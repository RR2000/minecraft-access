-- World settings applied in seconds (Raoul, 22/12/2026: "one save, choose to restart; while the settings are applied
-- the world is down with a generic explanation and comes back only once they are in"). The owners save every setting
-- with one form and choose: restart the world now, or apply at its next restart. The app still never touches the
-- game: it queues a command for minecraft-gate (settings_restart), which puts the world on hold and hands the request
-- to the settings agent of ferraglia on prod; the agent applies the settings and answers through the host command
-- `world-settings report`. ferraglia's repository stays the source of truth: its workflow commits the applied
-- changes later.

-- A change the agent already put in the world, before ferraglia's workflow commits it: 'applied' (applied_at). The
-- workflow still takes it (host command `pending`) and closes it as 'committed'.
ALTER TABLE world_setting_changes DROP CONSTRAINT world_setting_changes_status_check;
ALTER TABLE world_setting_changes ADD CONSTRAINT world_setting_changes_status_check
    CHECK (status IN ('pending', 'applied', 'committed', 'checked', 'rejected', 'cancelled'));
ALTER TABLE world_setting_changes ADD COLUMN applied_at timestamptz;

-- A restart asked from the Settings page. mode now: the world is put on hold and restarted at once; next: the
-- settings are applied as soon as the world sleeps (at once if it is asleep). requested: queued for the plugin;
-- waiting: mode next, the world is awake with players, the agent waits for it to sleep; applying: the agent is at
-- work; done / failed: its answer (message); cancelled: replaced by a newer request before the agent started.
CREATE TABLE world_restarts (
    id              bigserial PRIMARY KEY,
    world           text NOT NULL CHECK (world ~ '^[a-z0-9-]{1,32}$'),
    mode            text NOT NULL CHECK (mode IN ('now', 'next')),
    status          text NOT NULL DEFAULT 'requested'
                    CHECK (status IN ('requested', 'waiting', 'applying', 'done', 'failed', 'cancelled')),
    message         text CHECK (length(message) <= 300),
    command_id      bigint REFERENCES commands (id) ON DELETE SET NULL,
    requested_by    bigint REFERENCES people (id) ON DELETE SET NULL,
    requested_at    timestamptz NOT NULL DEFAULT now(),
    started_at      timestamptz,
    finished_at     timestamptz
);
CREATE INDEX world_restarts_world ON world_restarts (world, id DESC);

-- One more kind of panel command: the restart of a world for its new settings (minecraft-gate 1.9.0).
ALTER TABLE commands DROP CONSTRAINT commands_kind_check;
ALTER TABLE commands ADD CONSTRAINT commands_kind_check
    CHECK (kind IN ('wake', 'sleep', 'backup', 'kick', 'lobby', 'say', 'console', 'settings_restart'));
