-- One line per phase. RSS is a maximum per task, not the sum across processes.
WITH totals AS (
    SELECT run_id, sum(samples) AS samples, sum(bytes) AS bytes, sum(cpu_s) AS cpu,
           max(peak_kib) AS peak, sum(alarms) AS alarms, sum(diagnoses) AS diagnoses
    FROM benchmark.metrics GROUP BY run_id
), runs AS (
    SELECT *, extract(epoch FROM coalesce(finished,now())-started) AS seconds
    FROM benchmark.runs
)
SELECT started, id AS run_id, dataset_id, phase, status, workers, batch_size, target_bytes,
       samples, bytes, round(seconds,2) AS elapsed_s,
       round(bytes/1048576/nullif(seconds,0),3) AS mib_per_s,
       round(samples/nullif(seconds,0)) AS samples_per_s,
       round(cpu::numeric,2) AS cpu_s, round(peak/1024.0,2) AS max_task_rss_mib,
       alarms, diagnoses, error
FROM runs LEFT JOIN totals ON run_id = id ORDER BY started;
