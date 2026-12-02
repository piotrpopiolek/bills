-- ============================================================================
-- Migration: close receipts whose lines are already an accepted aggregate
-- ============================================================================
-- Purpose:
--   A to_verify bill whose every line is accepted and whose line totals equal
--   the receipt total is completed. A sum gap, including a discount that is
--   not a line, leaves the bill to_verify.
--
-- Existing rows:
--   Only status and updated_at change, and only for bills that already match.
-- ============================================================================

update bills as bill
set
    status = 'completed',
    updated_at = now()
where bill.status = 'to_verify'
  and bill.total_amount is not null
  and exists (
      select 1
      from bill_items as item
      where item.bill_id = bill.id
  )
  and not exists (
      select 1
      from bill_items as item
      where item.bill_id = bill.id
        and item.is_verified = false
  )
  and (
      select coalesce(sum(item.total_price), 0)
      from bill_items as item
      where item.bill_id = bill.id
  ) = bill.total_amount;
