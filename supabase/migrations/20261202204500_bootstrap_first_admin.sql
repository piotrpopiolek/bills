-- ============================================================================
-- Migration: bootstrap the first catalog administrator
-- ============================================================================
-- Purpose:
--   Shared catalog writes require is_admin. Existing rows were created as
--   ordinary users, so a database with no administrator promotes the earliest
--   account. Later accounts stay ordinary.
-- ============================================================================

update users
set
    is_admin = true,
    updated_at = now()
where id = (
    select id
    from users
    order by id
    limit 1
)
and not exists (
    select 1
    from users
    where is_admin
);
