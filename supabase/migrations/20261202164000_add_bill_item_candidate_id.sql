-- A receipt line can point at a product candidate before that name is in the catalog.
-- Table: bill_items. Adds nullable candidate_id. Existing rows stay null.

alter table bill_items
    add column candidate_id integer references product_candidates(id) on delete set null;

create index idx_bill_items_candidate_id on bill_items(candidate_id);

comment on column bill_items.candidate_id is
    'Pending product candidate chosen by the user. Cleared when the name becomes a product.';
