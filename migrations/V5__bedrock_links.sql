-- Bedrock and Java as one player. A person who owns an active Bedrock name (".Gamertag") and an active Java name links
-- them on the site; the plugin (minecraft-gate, through Floodgate) then lets the Bedrock player in as the Java name,
-- with its CRACKED UUID: the same inventory, position, XP and operator status. Separated again at any time.
--
-- bedrock_id: Floodgate's UUID of the Xbox account behind a Bedrock name (upper 64 bits zero, lower 64 = the XUID),
--   as the plugin first saw it online. A link holds only for that Xbox account: a gamertag given up and taken by
--   somebody else later is not the linked player.
-- linked_to: on the Bedrock row, the Java row it plays as. One Bedrock name per Java name.
ALTER TABLE names ADD COLUMN bedrock_id uuid;
ALTER TABLE names ADD COLUMN linked_to bigint REFERENCES names (id) ON DELETE SET NULL;
ALTER TABLE names ADD CONSTRAINT names_bedrock_id CHECK (bedrock_id IS NULL OR name ~ '^\.');
ALTER TABLE names ADD CONSTRAINT names_linked_from_bedrock
    CHECK (linked_to IS NULL OR (name ~ '^\.' AND bedrock_id IS NOT NULL));
CREATE UNIQUE INDEX names_linked_to ON names (linked_to) WHERE linked_to IS NOT NULL;

-- A link joins a Bedrock name to a Java name of the same person, whatever writes it (site, panel, by hand). A Bedrock
-- name that changes owner loses its link.
CREATE FUNCTION names_link_check() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE
    java names%ROWTYPE;
BEGIN
    IF TG_OP = 'UPDATE' AND NEW.person_id IS DISTINCT FROM OLD.person_id THEN
        NEW.linked_to := NULL;
    END IF;
    IF NEW.linked_to IS NULL THEN
        RETURN NEW;
    END IF;
    SELECT * INTO java FROM names WHERE id = NEW.linked_to;
    IF NOT FOUND OR java.name ~ '^\.' OR NEW.person_id IS NULL OR java.person_id IS DISTINCT FROM NEW.person_id THEN
        RAISE EXCEPTION 'a link joins a Bedrock name to a Java name of the same person'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER names_link_check_trg BEFORE INSERT OR UPDATE OF linked_to, person_id ON names
    FOR EACH ROW EXECUTE FUNCTION names_link_check();

-- A Java name that changes owner drops the link to it (the update gives the Bedrock row a new version: the plugin hears
-- of it at its next poll).
CREATE FUNCTION names_link_follow() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    UPDATE names SET linked_to = NULL
     WHERE linked_to = NEW.id AND person_id IS DISTINCT FROM NEW.person_id;
    RETURN NULL;
END $$;
CREATE TRIGGER names_link_follow_trg AFTER UPDATE OF person_id ON names
    FOR EACH ROW WHEN (OLD.person_id IS DISTINCT FROM NEW.person_id) EXECUTE FUNCTION names_link_follow();
