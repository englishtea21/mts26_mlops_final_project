CREATE TABLE predictions (
    id uuid PRIMARY KEY,
    session integer NOT NULL,
    score double precision NOT NULL CHECK (score BETWEEN 0 AND 1),
    decision text NOT NULL CHECK (decision IN ('ALLOW','BLOCK')),
    model_version text NOT NULL DEFAULT 'initial',
    threshold double precision CHECK (threshold BETWEEN 0 AND 1),
    vpn boolean NOT NULL,
    created timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON predictions (created DESC);

CREATE MATERIALIZED VIEW hourly AS
SELECT date_trunc('hour', created) AS bucket, count(*) AS requests,
       avg((decision='BLOCK')::int) AS block_rate,
       avg((decision='BLOCK')::int) FILTER (WHERE NOT vpn) AS fpr,
       avg((decision='BLOCK')::int) FILTER (WHERE vpn) AS recall,
       count(*) FILTER (WHERE vpn AND decision='ALLOW') AS missed
FROM predictions GROUP BY 1;
CREATE UNIQUE INDEX ON hourly(bucket);
CREATE ROLE dashboard LOGIN;
GRANT SELECT ON predictions, hourly TO dashboard;
