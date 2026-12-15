-- ============================================================================
-- Migration: canonicalize Polish legal forms in shops.name and merge duplicates
-- ============================================================================
-- Purpose:
--   Standardize Polish legal-form suffixes (e.g. sp. z.o.o., sp. z o. o.,
--   sp. z o.o. o.o. -> sp. z o.o.; s. a. -> s.a.; sp.k. -> sp. k.) on existing
--   shops rows so future OCR reads resolve to the same shop.
--
-- Affected objects:
--   - shops: merges rows that collide on (canonical_name, address), keeping the
--     existing canonical row or lowest id, then updates remaining names.
--   - bills: repoints shop_id from merged duplicate shops to the kept shop.
--   - product_index_aliases: repoints shop_id from merged duplicate shops.
--
-- Existing rows:
--   Only duplicate shop rows are deleted after their bills and aliases are
--   repointed; non-canonical shop names are updated in place.
-- ============================================================================

create temporary table _shop_legal_form_map as
with normalized as (
    select
        id,
        name as old_name,
        address,
        trim(
            regexp_replace(
                regexp_replace(
                    regexp_replace(
                        regexp_replace(
                            regexp_replace(
                                regexp_replace(
                                    regexp_replace(
                                        regexp_replace(
                                            regexp_replace(
                                                regexp_replace(
                                                    regexp_replace(
                                                        regexp_replace(
                                                            trim(regexp_replace(translate(lower(name), '"''„”«»‘’', ''), '\s+', ' ', 'g')),
                                                            '(^|[^.[:alnum:]_])sp[oó][lł]k[aą]\s+z\s+ograniczon[aą]\s+odpowiedzialno[sś]ci[aą](?=$|[\s,;])',
                                                            '\1sp. z o.o.',
                                                            'g'
                                                        ),
                                                        '(^|[^.[:alnum:]_])prost[aą]\s+sp[oó][lł]k[aą]\s+akcyjn[aą](?=$|[\s,;])',
                                                        '\1p.s.a.',
                                                        'g'
                                                    ),
                                                    '(^|[^.[:alnum:]_])sp[oó][lł]k[aą]\s+komandytowo[\s-]+akcyjn[aą](?=$|[\s,;])',
                                                    '\1s.k.a.',
                                                    'g'
                                                ),
                                                '(^|[^.[:alnum:]_])sp[oó][lł]k[aą]\s+akcyjn[aą](?=$|[\s,;])',
                                                '\1s.a.',
                                                'g'
                                            ),
                                            '(^|[^.[:alnum:]_])sp\.?\s*z\.?\s*[o0]\.?(?:\s*[o0]\.*)+(?=$|[\s,;])',
                                            '\1sp. z o.o.',
                                            'g'
                                        ),
                                        '(^|[^.[:alnum:]_])sp\. z o\.o\.(?:\s+sp\. z o\.o\.)+(?=$|[\s,;])',
                                        '\1sp. z o.o.',
                                        'g'
                                    ),
                                    '(^|[^.[:alnum:]_])p\.\s*s\.\s*a\.*(?=$|[\s,;])',
                                    '\1p.s.a.',
                                    'g'
                                ),
                                '(^|[^.[:alnum:]_])(?:sp|s)\.\s*k\.\s*a\.*(?=$|[\s,;])',
                                '\1s.k.a.',
                                'g'
                            ),
                            '(^|[^.[:alnum:]_])(?:sp(?:\.\s*|\s+)k\.*|s\.\s*k\.*)(?=$|[\s,;])',
                            '\1sp. k.',
                            'g'
                        ),
                        '(^|[^.[:alnum:]_])(?:sp(?:\.\s*|\s+)j\.*|s\.\s*j\.*)(?=$|[\s,;])',
                        '\1sp. j.',
                        'g'
                    ),
                    '(^|[^.[:alnum:]_])(?:sp(?:\.\s*|\s+)p\.*)(?=$|[\s,;])',
                    '\1sp. p.',
                    'g'
                ),
                '(^|[^.[:alnum:]_])(?:sp(?:\.\s*|\s+)c\.*|s\.\s*c\.*)(?=$|[\s,;])',
                '\1s.c.',
                'g'
            )
        ) as step1_name
    from shops
),
canonical as (
    select
        id,
        old_name,
        address,
        trim(
            regexp_replace(
                regexp_replace(
                    regexp_replace(
                        regexp_replace(
                            regexp_replace(
                                regexp_replace(
                                    regexp_replace(
                                        regexp_replace(
                                            step1_name,
                                            '(^|[^.[:alnum:]_])sp[oó][lł]k[aą]\s+komandytow[aą](?=$|[\s,;])',
                                            '\1sp. k.',
                                            'g'
                                        ),
                                        '(^|[^.[:alnum:]_])sp[oó][lł]k[aą]\s+jawn[aą](?=$|[\s,;])',
                                        '\1sp. j.',
                                        'g'
                                    ),
                                    '(^|[^.[:alnum:]_])sp[oó][lł]k[aą]\s+cywiln[aą](?=$|[\s,;])',
                                    '\1s.c.',
                                    'g'
                                ),
                                '(^|[^.[:alnum:]_])sp[oó][lł]k[aą]\s+partnersk[aą](?=$|[\s,;])',
                                '\1sp. p.',
                                'g'
                            ),
                            '(^|[^.[:alnum:]_])s\.\s*a(?:\.\s*a)*\.+(?=$|[\s,;])',
                            '\1s.a.',
                            'g'
                        ),
                        '(^|[^.[:alnum:]_])s\.\s*a(?=$|[\s,;])',
                        '\1s.a.',
                        'g'
                    ),
                    '(\s)s\s*a(?=$|[,;])',
                    '\1s.a.',
                    'g'
                ),
                '[,;]+$',
                '',
                'g'
            )
        ) as canonical_name
    from normalized
)
select
    id,
    old_name,
    canonical_name,
    first_value(id) over (
        partition by canonical_name, address
        order by (old_name = canonical_name) desc, id asc
    ) as keeper_id
from canonical;

update bills
set
    shop_id = map.keeper_id,
    updated_at = now()
from _shop_legal_form_map as map
where bills.shop_id = map.id
  and map.id <> map.keeper_id;

update product_index_aliases
set
    shop_id = map.keeper_id,
    updated_at = now()
from _shop_legal_form_map as map
where product_index_aliases.shop_id = map.id
  and map.id <> map.keeper_id;

delete from shops
using _shop_legal_form_map as map
where shops.id = map.id
  and map.id <> map.keeper_id;

update shops
set
    name = map.canonical_name,
    updated_at = now()
from _shop_legal_form_map as map
where shops.id = map.id
  and map.id = map.keeper_id
  and shops.name <> map.canonical_name;

drop table _shop_legal_form_map;
