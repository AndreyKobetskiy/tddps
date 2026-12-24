BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SELECT EXISTS (SELECT FROM benchmark.runs WHERE id=:'run_id' AND phase='batch') AS found \gset
\if :found
\else
  \echo Пакетный запуск :run_id не найден. Проверьте VERIFY_PROJECT и RUN_ID.
  DO $$ BEGIN RAISE EXCEPTION 'Нет прогона для проверки'; END $$;
\endif

SELECT r.dataset_id, r.status, r.target_bytes, d.steps, d.ready
FROM benchmark.runs r JOIN raw.datasets d USING (dataset_id)
WHERE r.id=:'run_id' \gset
\echo Прогон :run_id · статус :status
\echo Датасет :dataset_id
\echo Пересчитываю объём показаний в raw.samples. Это может занять несколько минут.

WITH source AS (
    SELECT machine_id, count(*) AS n, sum(octet_length(readings::text)) AS bytes,
           min(seq) AS first_step, max(seq) AS last_step
    FROM raw.samples WHERE dataset_id=:'dataset_id' GROUP BY machine_id
), batches AS (
    SELECT machine_id, bytes, samples, end_seq,
           lag(end_seq, 1, 0) OVER (PARTITION BY machine_id ORDER BY end_seq) AS prev
    FROM benchmark.metrics WHERE run_id=:'run_id'
), processed AS (
    SELECT machine_id, sum(samples) AS n, sum(bytes) AS bytes,
           bool_and(samples > 0 AND end_seq - prev = samples) AS continuous
    FROM batches GROUP BY machine_id
)
SELECT coalesce(sum(s.n),0) AS raw_n, coalesce(sum(p.n),0) AS done_n,
       coalesce(sum(s.bytes),0) AS raw_bytes, coalesce(sum(p.bytes),0) AS done_bytes,
       count(s.machine_id) AS machines,
       count(*) = 6 AND bool_and(coalesce(
           s.machine_id BETWEEN 1 AND 6 AND s.n = :steps AND s.first_step = 0
           AND s.last_step = :steps - 1 AND p.continuous
           AND s.n = p.n AND s.bytes = p.bytes, false)) AS complete
FROM source s FULL JOIN processed p USING (machine_id) \gset

SELECT label AS "Данные", n AS "Записей", bytes AS "Байт",
       round(bytes / 1000000000.0, 6) AS "ГБ",
       round(bytes / 1073741824.0, 8) AS "ГиБ"
FROM (VALUES ('Исходные', :raw_n, :raw_bytes),
             ('Обработанные', :done_n, :done_bytes)) AS t(label,n,bytes);

SELECT :machines AS "Объектов",
       round(100.0 * :done_bytes / nullif(:raw_bytes,0), 4) AS "Обработано, %",
       :raw_bytes - :done_bytes AS "Разница, байт",
       :raw_n - :done_n AS "Разница, записей";

SELECT :'status'='done' AND :'ready'::boolean AND :'complete'::boolean
       AND :raw_bytes >= 10737418240 AND :raw_bytes = :target_bytes AS verified \gset
\if :verified
  \echo ПОДТВЕРЖДЕНО — обработано 100% исходных данных, не менее 10 ГиБ.
\else
  DO $$ BEGIN RAISE EXCEPTION 'Проверка не пройдена. Сверьте статус, объём и полноту пакетов по объектам.'; END $$;
\endif
COMMIT;
