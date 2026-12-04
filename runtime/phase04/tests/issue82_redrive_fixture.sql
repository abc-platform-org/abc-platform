-- Local synthetic test only. Do not install this as a runtime migration.
WITH admissible AS (
    SELECT j.upstream_handoff,j.session_id,j.tenant_id,j.branch_id,j.state_version,
           j.attempts,j.failure_code,i.correlation_id
    FROM abc.eng06_ci_jobs j
    JOIN abc.sessions s
      ON (s.session_id,s.tenant_id,s.branch_id,s.state_version)
       = (j.session_id,j.tenant_id,j.branch_id,j.state_version)
    JOIN abc.eng19_review_inbox i
      ON i.handoff_id=j.upstream_handoff AND i.from_engine='ENG-04' AND i.to_engine='ENG-05'
     AND (i.session_id,i.tenant_id,i.branch_id,i.state_version)
       = (j.session_id,j.tenant_id,j.branch_id,j.state_version)
    JOIN abc.eng19_synthetic_outbox o ON o.handoff_id=j.upstream_handoff
    JOIN abc.eng19_synthetic_results r ON r.handoff_id=o.handoff_id
    JOIN abc.eng19_synthetic_jobs src ON src.handoff_id=o.handoff_id
    JOIN abc.consent_evidence c
      ON (c.session_id,c.tenant_id,c.branch_id,c.client_id)
       = (s.session_id,s.tenant_id,s.branch_id,s.client_id)
    WHERE session_user='postgres'
      AND j.upstream_handoff=%(handoff)s AND j.session_id=%(session)s
      AND i.correlation_id=%(correlation)s AND j.tenant_id=%(tenant)s
      AND j.branch_id=%(branch)s AND j.state_version=%(version)s
      AND j.status='DLQ' AND j.attempts=3 AND j.failure_code='CI_LEASE_EXHAUSTED'
      AND j.lease_token IS NULL AND j.lease_until IS NULL
      AND s.state='CREATED' AND c.status='ACTIVE' AND c.verified_at IS NOT NULL
      AND c.revoked_at IS NULL AND c.valid_until>clock_timestamp()
      AND c.purpose @> ARRAY['AI_PROCESSING','INTERNAL_HANDOFF']::text[]
      AND o.from_engine='ENG-05' AND o.to_engine='ENG-06'
      AND o.status='BLOCKED_PENDING_AUTHORITY' AND o.artifact_sha256=r.output_sha256
      AND r.engine_id='ENG-05' AND src.status='ACKED'
      AND (src.session_id,src.tenant_id,src.branch_id,src.state_version,src.consumer_id)
        = (j.session_id,j.tenant_id,j.branch_id,j.state_version,j.consumer_id)
      AND encode(sha256(r.output_bytes),'hex')=r.output_sha256
      AND encode(sha256(src.source_bytes),'hex')=src.source_sha256
      AND NOT EXISTS (SELECT FROM abc.eng06_ci_results v WHERE v.upstream_handoff=j.upstream_handoff)
    ORDER BY c.consent_id
    LIMIT 1 FOR UPDATE OF j FOR SHARE OF s,c
),
recorded AS (
    INSERT INTO abc.issue82_ci_redrive
        (upstream_handoff,request_id,operator_login,session_id,correlation_id,tenant_id,
         branch_id,state_version,previous_attempts,previous_failure)
    SELECT upstream_handoff,%(request)s,session_user,session_id,correlation_id,tenant_id,
           branch_id,state_version,attempts,failure_code
    FROM admissible
    ON CONFLICT DO NOTHING
    RETURNING upstream_handoff
)
UPDATE abc.eng06_ci_jobs j
SET status='QUEUED', attempts=0, failure_code=NULL,
    available_at=clock_timestamp(), updated_at=clock_timestamp()
FROM recorded WHERE j.upstream_handoff=recorded.upstream_handoff
RETURNING j.upstream_handoff
