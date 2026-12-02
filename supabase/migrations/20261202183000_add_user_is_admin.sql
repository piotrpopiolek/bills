-- Shared catalog writes require an administrator. Existing accounts stay ordinary users.
-- Table: users. Adds users.is_admin, not null, default false. Existing rows become false.

alter table users
    add column is_admin boolean not null default false;

comment on column users.is_admin is
    'When true, the user may change the shared catalog. Ordinary accounts cannot.';
