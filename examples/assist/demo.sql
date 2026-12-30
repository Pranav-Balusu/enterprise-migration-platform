WITH job AS (
  SELECT we.wip_entity_id, we.wip_entity_name job_no
  FROM apps.wip_entities we
  WHERE we.wip_entity_name = NVL(:p_job_number, we.wip_entity_name)
)
SELECT j.job_no FROM job j ORDER BY j.job_no;
