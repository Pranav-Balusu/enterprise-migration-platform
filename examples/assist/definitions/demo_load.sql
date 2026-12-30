-- Fictional demo load code
INSERT INTO demo_job_dim (wip_entity_id, job_no)
SELECT we.wip_entity_id, we.wip_entity_name FROM apps.wip_entities we;
