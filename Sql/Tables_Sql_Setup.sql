CREATE EXTENSION IF NOT EXISTS citext;

CREATE TABLE IF NOT EXISTS users (
    id         CHAR(8)     PRIMARY KEY,
    name       CITEXT      NOT NULL UNIQUE,   -- case-insensitive unique name
    lvl        VARCHAR(10) NOT NULL DEFAULT 'user',
    active     BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_login TIMESTAMPTZ NULL
);

CREATE TABLE IF NOT EXISTS credentials (
    id          CHAR(8)  PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    hashed_pass CHAR(64) NOT NULL
);

CREATE TABLE IF NOT EXISTS admin_requests (
    id         CHAR(8)     PRIMARY KEY,
    user_id    CHAR(8)     NOT NULL,
    status     VARCHAR(10) NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_by CHAR(8)     NULL,
    decided_at TIMESTAMPTZ NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    id         CHAR(64)    PRIMARY KEY,
    user_id    CHAR(8)     NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS sections (
    id         CHAR(8)     PRIMARY KEY,
    name       CITEXT      NOT NULL UNIQUE,   -- case-insensitive unique name
    prefix     VARCHAR(20) NOT NULL,
    active     BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS spots (
    id             CHAR(8)     PRIMARY KEY,
    section_id     CHAR(8)     NOT NULL,
    label          VARCHAR(50) NOT NULL,
    active         BOOLEAN     NOT NULL DEFAULT TRUE,
    occupied_since TIMESTAMPTZ NULL,
    occupied_by    CHAR(8)     NULL,
    CONSTRAINT uq_spots_section_label UNIQUE (section_id, label)
);
