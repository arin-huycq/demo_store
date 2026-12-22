-- Only the external Store dependency is simulated. Chat DDL comes from src/main/resources/db.
-- Load exclusively in the isolated test schema. This is not a Store authentication schema.
CREATE TABLE users (
    user_id    uuid PRIMARY KEY,
    username   text,
    avatar_url text
);
