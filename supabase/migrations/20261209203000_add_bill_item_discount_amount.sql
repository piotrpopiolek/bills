-- Item-level discount deducted from quantity * unit_price on a receipt line.
-- Table: bill_items. Adds discount_amount numeric(12,2) not null default 0.00
-- with a non-negative check constraint. Existing rows become 0.00.

alter table bill_items
    add column discount_amount numeric(12,2) not null default 0.00;

alter table bill_items
    add constraint check_discount_amount_non_negative check (discount_amount >= 0);

comment on column bill_items.discount_amount is
    'Item-level discount deducted from quantity * unit_price. total_price stores the paid amount.';
