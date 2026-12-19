DROP TABLE IF EXISTS dbo.spots;          -- child of sections (and old Section)
DROP TABLE IF EXISTS dbo.sections;       -- new table name
DROP TABLE IF EXISTS dbo.Section;        -- old table name from before
DROP TABLE IF EXISTS dbo.sessions;
DROP TABLE IF EXISTS dbo.admin_requests;
DROP TABLE IF EXISTS dbo.credentials;    -- child of users
DROP TABLE IF EXISTS dbo.users;

CREATE TABLE dbo.users (
    id         CHAR(8)        PRIMARY KEY,
    name       NVARCHAR(30)   NOT NULL UNIQUE,
    lvl        VARCHAR(10)    NOT NULL DEFAULT 'user',
    active     BIT            NOT NULL DEFAULT 1,
    created_at DATETIMEOFFSET NOT NULL DEFAULT SYSDATETIMEOFFSET(),
    last_login DATETIMEOFFSET NULL
);

CREATE TABLE dbo.credentials (
    id          CHAR(8)  PRIMARY KEY,
    hashed_pass CHAR(64) NOT NULL,
    CONSTRAINT FK_credentials_user
        FOREIGN KEY (id) REFERENCES dbo.users(id) ON DELETE CASCADE
);

CREATE TABLE dbo.admin_requests (
    id         CHAR(8)        PRIMARY KEY,
    user_id    CHAR(8)        NOT NULL,
    status     VARCHAR(10)    NOT NULL DEFAULT 'pending',
    created_at DATETIMEOFFSET NOT NULL DEFAULT SYSDATETIMEOFFSET(),
    decided_by CHAR(8)        NULL,
    decided_at DATETIMEOFFSET NULL
);

CREATE TABLE dbo.sessions (
    id         CHAR(64)       PRIMARY KEY,
    user_id    CHAR(8)        NOT NULL,
    expires_at DATETIMEOFFSET NOT NULL
);

CREATE TABLE dbo.sections (
    id         CHAR(8)        PRIMARY KEY,
    name       NVARCHAR(30)   NOT NULL UNIQUE,
    prefix     NVARCHAR(20)   NOT NULL,
    active     BIT            NOT NULL DEFAULT 1,
    created_at DATETIMEOFFSET NOT NULL DEFAULT SYSDATETIMEOFFSET()
);

CREATE TABLE dbo.spots (
    id             CHAR(8)        PRIMARY KEY,
    section_id     CHAR(8)        NOT NULL,
    label          NVARCHAR(50)   NOT NULL,
    active         BIT            NOT NULL DEFAULT 1,
    occupied_since DATETIMEOFFSET NULL,
    occupied_by    CHAR(8)        NULL,
    CONSTRAINT UQ_spots_section_label
        UNIQUE (section_id, label)
);