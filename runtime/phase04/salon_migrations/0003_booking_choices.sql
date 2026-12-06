-- A dedicated definer can check conflicts without exposing any underlying booking.
CREATE ROLE abc_calendar_availability NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS;
GRANT USAGE ON SCHEMA abc,abc_calendar TO abc_calendar_availability;
GRANT SELECT ON abc.memberships,abc_calendar.branch_config,
 abc_calendar.services,abc_calendar.staff_windows TO abc_calendar_availability;
GRANT SELECT (tenant_id,branch_id,specialist_id,specialist_issuer,start_at,end_at,state)
 ON abc_calendar.appointments TO abc_calendar_availability;

CREATE POLICY calendar_availability_membership ON abc.memberships FOR SELECT
 TO abc_calendar_availability USING (active AND issuer=current_setting('abc.issuer',true)
 AND subject=current_setting('abc.subject',true) AND role IN ('SALON_MANAGER','RECEPTION','SPECIALIST'));
CREATE POLICY calendar_availability_branches ON abc_calendar.branch_config FOR SELECT
 TO abc_calendar_availability USING (EXISTS (
 SELECT 1 FROM abc.memberships m WHERE m.tenant_id=branch_config.tenant_id AND m.branch_id=branch_config.branch_id));
CREATE POLICY calendar_availability_busy_intervals ON abc_calendar.appointments FOR SELECT
 TO abc_calendar_availability USING (EXISTS (
 SELECT 1 FROM abc.memberships m WHERE m.tenant_id=appointments.tenant_id
 AND m.role IN ('SALON_MANAGER','RECEPTION')));

CREATE FUNCTION abc_calendar.booking_choices(b text, s text, local_day date)
RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER STABLE SET search_path=pg_catalog
AS $$
DECLARE
    cfg abc_calendar.branch_config;
    matching int;
    lo timestamptz;
    hi timestamptz;
    minutes int;
    result jsonb;
BEGIN
    IF b IS NULL AND s IS NULL AND local_day IS NULL THEN
        SELECT coalesce(jsonb_agg(x.branch_id ORDER BY x.branch_id),'[]'::jsonb) INTO result
          FROM (
            SELECT m.branch_id FROM abc.memberships m
            LEFT JOIN abc_calendar.branch_config bc USING(tenant_id,branch_id)
            GROUP BY m.branch_id HAVING count(DISTINCT m.tenant_id)=1 AND
              bool_or(m.role IN ('SALON_MANAGER','RECEPTION') AND bc.timezone IS NOT NULL
                 AND bc.timezone IN (SELECT name FROM pg_timezone_names))
            ORDER BY m.branch_id LIMIT 257
          ) x;
        IF jsonb_array_length(result)>256 THEN RAISE EXCEPTION 'calendar_choices_limit'; END IF;
        RETURN jsonb_build_object('kind','branches','items',result);
    END IF;
    IF b IS NULL OR (s IS NULL)<>(local_day IS NULL)
       OR local_day NOT BETWEEN DATE '2000-01-01' AND DATE '2099-12-31'
       THEN RAISE EXCEPTION 'calendar_choices_invalid'; END IF;
    SELECT count(DISTINCT x.tenant_id) INTO matching FROM abc.memberships x WHERE x.branch_id=b;
    IF matching<>1 OR NOT EXISTS (
      SELECT 1 FROM abc.memberships m WHERE m.branch_id=b AND m.role IN ('SALON_MANAGER','RECEPTION')
    ) THEN RAISE EXCEPTION 'calendar_choices_denied'; END IF;
    SELECT * INTO cfg FROM abc_calendar.branch_config x WHERE x.branch_id=b;
    IF cfg.timezone IS NULL OR NOT EXISTS (SELECT 1 FROM pg_timezone_names WHERE name=cfg.timezone) THEN
        RAISE EXCEPTION 'calendar_choices_denied';
    END IF;

    IF s IS NULL THEN
        SELECT coalesce(jsonb_agg(jsonb_build_object('service_id',x.service_id,'minutes',x.duration_minutes)
          ORDER BY x.service_id),'[]'::jsonb) INTO result FROM
          (SELECT service_id,duration_minutes FROM abc_calendar.services
           WHERE tenant_id=cfg.tenant_id AND branch_id=b AND released ORDER BY service_id LIMIT 257) x;
        IF jsonb_array_length(result)>256 THEN RAISE EXCEPTION 'calendar_choices_limit'; END IF;
        RETURN jsonb_build_object('kind','services','branch_id',b,'timezone',cfg.timezone,'items',result);
    END IF;

    SELECT duration_minutes INTO minutes FROM abc_calendar.services
      WHERE tenant_id=cfg.tenant_id AND branch_id=b AND service_id=s AND released;
    IF minutes IS NULL THEN RAISE EXCEPTION 'calendar_choices_denied'; END IF;
    lo:=local_day::timestamp AT TIME ZONE cfg.timezone;
    hi:=(local_day+1)::timestamp AT TIME ZONE cfg.timezone;

    WITH grid AS (
      SELECT x AS starts,x+make_interval(mins=>minutes) AS ends
      FROM generate_series(lo,hi,interval '15 minutes') AS x
      WHERE x>=CURRENT_TIMESTAMP AND x+make_interval(mins=>minutes)<=hi
    ), qualified AS (
      SELECT g.starts,g.ends,w.specialist_id,min(w.specialist_issuer) AS issuer
      FROM grid g JOIN abc_calendar.staff_windows w
        ON w.tenant_id=cfg.tenant_id AND w.branch_id=b AND w.service_id=s AND w.qualified
        AND w.opens_at<=g.starts AND w.closes_at>=g.ends
      GROUP BY g.starts,g.ends,w.specialist_id HAVING count(DISTINCT w.specialist_issuer)=1
    ), busy AS MATERIALIZED (
      SELECT a.branch_id,a.specialist_id,a.specialist_issuer,a.start_at,a.end_at
      FROM abc_calendar.appointments a
      WHERE a.tenant_id=cfg.tenant_id AND a.state IN ('CONFIRMED','IN_SERVICE')
        AND a.start_at<hi AND a.end_at>lo
    ), capacity AS (
      SELECT g.starts FROM grid g WHERE NOT EXISTS (
        SELECT 1 FROM (
          SELECT g.starts AS p UNION
          SELECT a.start_at FROM busy a WHERE a.branch_id=b AND g.starts<a.start_at AND a.start_at<g.ends
        ) points WHERE (SELECT count(*) FROM busy a WHERE a.branch_id=b AND a.start_at<=p AND p<a.end_at)>=cfg.capacity
      )
    ), eligible AS (
      SELECT q.* FROM qualified q JOIN capacity c USING (starts)
      WHERE NOT EXISTS (
        SELECT 1 FROM busy a WHERE a.specialist_id=q.specialist_id AND a.specialist_issuer=q.issuer
          AND a.start_at<q.ends AND q.starts<a.end_at
      )
      ORDER BY q.specialist_id,q.starts LIMIT 5001
    )
    SELECT coalesce(jsonb_agg(jsonb_build_object('specialist_id',specialist_id,
      'start_at',to_char(starts AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
      'end_at',to_char(ends AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'))
      ORDER BY specialist_id,starts),'[]'::jsonb) INTO result FROM eligible;
    IF jsonb_array_length(result)>5000 THEN RAISE EXCEPTION 'calendar_choices_limit'; END IF;
    RETURN jsonb_build_object('kind','slots','branch_id',b,'service_id',s,'day',local_day::text,
                             'timezone',cfg.timezone,'items',result);
END $$;
ALTER FUNCTION abc_calendar.booking_choices(text,text,date) OWNER TO abc_calendar_availability;
REVOKE ALL ON FUNCTION abc_calendar.booking_choices(text,text,date) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION abc_calendar.booking_choices(text,text,date) TO abc_calendar_runtime;
