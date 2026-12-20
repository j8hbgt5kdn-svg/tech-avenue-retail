-- Optional. Run only on the WHOLESALE PostgreSQL 16+ database, after review.
-- Does not change wholesale product data. Use a new dedicated LOGIN role
-- tech_avenue_reader, with a unique securely generated password (not in this file).
-- Check that it has no inherited privileges or membership in other roles.
-- Source product schema from local MIROPTOM 4.2.5 archive; production not verified.
CREATE OR REPLACE VIEW public.tech_avenue_catalog AS
SELECT COALESCE(NULLIF(trim(p.sheet_sku), ''), 'MIROPTOM-ID-' || p.id) AS sku,
       p.name, COALESCE(p.category, 'Другое') AS category,
       GREATEST(COALESCE(p.stock,0),0) AS stock,
       COALESCE((
         SELECT jsonb_agg(photo ORDER BY ord) FROM (
           SELECT photo, min(ord) AS ord FROM (
             SELECT p.image AS photo, 0::bigint AS ord
             UNION ALL
             SELECT value, ordinality FROM jsonb_array_elements_text(
               CASE WHEN p.gallery IS JSON ARRAY THEN p.gallery::jsonb ELSE '[]'::jsonb END
             ) WITH ORDINALITY AS g(value, ordinality)
           ) AS all_photos
           WHERE photo ~ '^https://[^[:space:]]+$'
           GROUP BY photo ORDER BY min(ord) LIMIT 5
         ) AS limited
       ), '[]'::jsonb) AS photos,
       jsonb_strip_nulls(jsonb_build_object(
         'Мощность', substring(p.description from '(?i)([0-9]+([.,][0-9]+)?[ ]*(Вт|W))'),
         'Скорость', substring(p.description from '(?i)([0-9]+([.,][0-9]+)?[ ]*км/ч)'),
         'Напряжение', substring(p.description from '(?i)([0-9]+([.,][0-9]+)?[ ]*(В|V)([^[:alpha:]]|$))'),
         'Ёмкость аккумулятора', substring(p.description from '(?i)([0-9]+([.,][0-9]+)?[ ]*(А[· -]?ч|Ah))'),
         'Размер колёс', substring(p.description from '(?i)([0-9]+([.,][0-9]+)?[ ]*(дюйм[а-я]*|″))')
       )) AS specs
FROM public.products p
WHERE p.active=1 AND p.name IS NOT NULL AND trim(p.name)<>'';
-- Before granting, inspect results and make sure only retail-public photos are exposed.
-- SELECT sku,name,category,stock,photos,specs FROM public.tech_avenue_catalog LIMIT 10;
-- CREATE ROLE tech_avenue_reader LOGIN PASSWORD '...';  -- set separately, never commit
-- GRANT USAGE ON SCHEMA public TO tech_avenue_reader;
-- GRANT SELECT ON public.tech_avenue_catalog TO tech_avenue_reader;
-- Verify that SELECT on public.products and wholesale customer/order tables is DENIED.
-- Do not grant table-wide privileges. Use a separate database/role for the retail writes.
