-- Bedrock players (Geyser + Floodgate) cannot click the link of the waiting room: the plugin gives them a short code
-- to type on /code, which only redirects to that link. Kept 10 minutes at most, used once, dropped by the plugin when
-- the player leaves or gets in. Only a keyed hash of the code is stored.
CREATE TABLE link_codes (
    hash            bytea PRIMARY KEY,                  -- HMAC-SHA256(SIGNING_KEY, code)
    token           text NOT NULL CHECK (length(token) <= 400),
    name            text NOT NULL,                      -- the Bedrock name of the link: one live code per name
    expires_at      timestamptz NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now()
);

-- Bedrock names as Floodgate makes them: "." + the gamertag (spaces as "_"), 16 characters in all; always premium.
ALTER TABLE names DROP CONSTRAINT names_name_check;
ALTER TABLE names ADD CONSTRAINT names_name_check
    CHECK (name ~ '^([A-Za-z0-9_]{3,16}|\.[A-Za-z0-9_]{1,15})$');
ALTER TABLE names ADD CONSTRAINT names_bedrock_premium CHECK (name !~ '^\.' OR premium);
