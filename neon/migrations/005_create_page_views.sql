CREATE TABLE public.page_views (
    page_view_id uuid PRIMARY KEY,
    session_id uuid NOT NULL REFERENCES public.visit_sessions (session_id)
        ON DELETE CASCADE,
    page_path varchar(512) NOT NULL,
    viewed_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX page_views_session_idx ON public.page_views (session_id);
CREATE INDEX page_views_path_viewed_at_idx
    ON public.page_views (page_path, viewed_at);
CREATE INDEX page_views_viewed_at_idx ON public.page_views (viewed_at);
