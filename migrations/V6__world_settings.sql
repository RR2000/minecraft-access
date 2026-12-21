-- World settings managed by the players (minecraft-access#15). The admin names the owners of a world; the owners (and
-- the admin) ask for a change of a few settings on the world's Settings page. The app never touches the game: a job
-- of ferraglia takes the pending changes, checks them against its whitelist, commits them and answers here (status);
-- the world gets them at its next start with nobody on it.

-- Owners of a world: 0..n people, named by the admin. The world is the name of worlds.json (no foreign key: the worlds
-- live in the code and in ferraglia, not in this database).
CREATE TABLE world_owners (
    world           text NOT NULL CHECK (world ~ '^[a-z0-9-]{1,32}$'),
    person_id       bigint NOT NULL REFERENCES people (id) ON DELETE CASCADE,
    added_at        timestamptz NOT NULL DEFAULT now(),
    added_by        bigint REFERENCES people (id) ON DELETE SET NULL,
    PRIMARY KEY (world, person_id)
);
CREATE INDEX world_owners_person ON world_owners (person_id);

-- Settings the admin locked for a world: the owners see them, only the admin changes them.
CREATE TABLE world_setting_locks (
    world           text NOT NULL CHECK (world ~ '^[a-z0-9-]{1,32}$'),
    setting         text NOT NULL CHECK (setting ~ '^[a-z_]{1,40}$'),
    locked_at       timestamptz NOT NULL DEFAULT now(),
    locked_by       bigint REFERENCES people (id) ON DELETE SET NULL,
    PRIMARY KEY (world, setting)
);

-- Changes asked on the Settings page, and what ferraglia answered. One pending change per world and setting (a new
-- one replaces it). pending: not taken by ferraglia yet; committed: in ferraglia (commit), the world gets it at its
-- next start; checked: test environment (develop), valid but applied nowhere; rejected: ferraglia said no (reason);
-- cancelled: withdrawn before ferraglia took it (by who asked, another owner, the admin or a lock).
CREATE TABLE world_setting_changes (
    id              bigserial PRIMARY KEY,
    world           text NOT NULL CHECK (world ~ '^[a-z0-9-]{1,32}$'),
    setting         text NOT NULL CHECK (setting ~ '^[a-z_]{1,40}$'),
    value           jsonb NOT NULL,
    status          text NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'committed', 'checked', 'rejected', 'cancelled')),
    reason          text CHECK (length(reason) <= 300),
    commit_sha      text CHECK (commit_sha IS NULL OR commit_sha ~ '^[0-9a-f]{7,40}$'),
    requested_by    bigint REFERENCES people (id) ON DELETE SET NULL,
    requested_at    timestamptz NOT NULL DEFAULT now(),
    closed_at       timestamptz,
    closed_by       bigint REFERENCES people (id) ON DELETE SET NULL      -- who cancelled it (NULL: ferraglia)
);
CREATE UNIQUE INDEX world_setting_changes_one_pending ON world_setting_changes (world, setting)
    WHERE status = 'pending';
CREATE INDEX world_setting_changes_world ON world_setting_changes (world, id DESC);
