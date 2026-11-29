CREATE TABLE public.visit_sessions (
    session_id uuid PRIMARY KEY,
    visitor_id uuid NOT NULL REFERENCES public.site_visitors (visitor_id)
        ON DELETE CASCADE,
    started_at timestamptz NOT NULL DEFAULT now(),
    last_seen_at timestamptz NOT NULL DEFAULT now(),
    request_count bigint NOT NULL DEFAULT 1 CHECK (request_count > 0),
    country_code varchar(2),
    region_code varchar(16),
    landing_page varchar(512),
    referrer_hostname varchar(253),
    utm_source varchar(200),
    utm_medium varchar(200),
    utm_campaign varchar(200),
    utm_term varchar(200),
    utm_content varchar(200),
    CONSTRAINT session_timestamps CHECK (last_seen_at >= started_at)
);

CREATE INDEX visit_sessions_visitor_last_seen_idx
    ON public.visit_sessions (visitor_id, last_seen_at DESC);
CREATE INDEX visit_sessions_started_at_idx
    ON public.visit_sessions (started_at);
