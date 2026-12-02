import os
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import psycopg
from flask import Blueprint, current_app, make_response, request

from .db import connect_postgres
from .geolocation import visit_location

visits = Blueprint("visits", __name__)
VISITOR_COOKIE = "visitor_id"
CAMPAIGN_FIELDS = ("utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content")


def attribution(data):
    values = {}
    for field, limit in (("landing_page", 512), ("referrer", 2048),
                         *((field, 200) for field in CAMPAIGN_FIELDS)):
        value = data.get(field)
        if value is not None and (
            not isinstance(value, str) or len(value) > limit
            or any(ord(char) < 32 or 0xD800 <= ord(char) <= 0xDFFF for char in value)
        ):
            raise ValueError("Invalid attribution field")
        values[field] = (value.strip() or None) if value else None

    path = values["landing_page"]
    if path:
        if not path.startswith("/") or path.startswith("//") or "\\" in path:
            raise ValueError("Landing page must be a relative path")
        values["landing_page"] = urlsplit(path).path

    referrer = values.pop("referrer")
    values["referrer_hostname"] = None
    if referrer:
        url = urlsplit(referrer)
        if url.scheme not in ("http", "https") or not url.hostname:
            raise ValueError("Invalid referrer")
        hostname = url.hostname.encode("idna").decode("ascii").lower()
        if len(hostname) > 253 or any(char.isspace() for char in hostname):
            raise ValueError("Invalid referrer hostname")
        values["referrer_hostname"] = hostname
    return values

@visits.post("/api/visit")
def record_visit():
    request.max_content_length = 8 * 1024
    data = request.get_json(silent=True) if request.get_data() else {}
    if not isinstance(data, dict):
        return {"error": "Send a JSON object."}, 400
    try:
        values = attribution(data)
    except (ValueError, UnicodeError):
        return {"error": "Invalid visit attribution."}, 400

    try:
        visitor_id = UUID(request.cookies.get(VISITOR_COOKIE, ""))
        new_visitor = False
    except ValueError:
        visitor_id = uuid4()
        new_visitor = True

    try:
        with connect_postgres() as connection:
            connection.execute(
                """
                INSERT INTO public.site_visitors AS visitors (visitor_id)
                VALUES (%s)
                ON CONFLICT (visitor_id) DO UPDATE
                SET last_seen_at = GREATEST(visitors.last_seen_at, EXCLUDED.last_seen_at)
                """,
                (visitor_id,),
            )
            session = connection.execute(
                """
                UPDATE public.visit_sessions
                SET last_seen_at = GREATEST(last_seen_at, now()),
                    request_count = request_count + 1
                WHERE session_id = (
                    SELECT session_id FROM public.visit_sessions
                    WHERE visitor_id = %s
                      AND last_seen_at > now() - interval '30 minutes'
                    ORDER BY last_seen_at DESC LIMIT 1
                )
                RETURNING session_id
                """,
                (visitor_id,),
            ).fetchone()
            if session is None:
                session_id = uuid4()
                country, region, region_name = visit_location()
                connection.execute(
                    """
                    INSERT INTO public.visit_sessions (
                        session_id, visitor_id, country_code, region_code,
                        region_name, landing_page, referrer_hostname, utm_source, utm_medium,
                        utm_campaign, utm_term, utm_content
                    ) VALUES (
                        %(session_id)s, %(visitor_id)s, %(country)s, %(region)s,
                        %(region_name)s, %(landing_page)s, %(referrer_hostname)s, %(utm_source)s,
                        %(utm_medium)s, %(utm_campaign)s, %(utm_term)s, %(utm_content)s
                    )
                    """,
                    {**values, "session_id": session_id, "visitor_id": visitor_id,
                     "country": country, "region": region, "region_name": region_name},
                )
            else:
                session_id = session[0]

            if values["landing_page"]:
                connection.execute(
                    """
                    INSERT INTO public.page_views (page_view_id, session_id, page_path)
                    VALUES (%s, %s, %s)
                    """,
                    (uuid4(), session_id, values["landing_page"]),
                )
    except (KeyError, psycopg.Error):
        current_app.logger.error("Could not record site visit.")
        return "", 503

    response = make_response("", 204)
    response.headers["Cache-Control"] = "no-store"
    if new_visitor:
        response.set_cookie(
            VISITOR_COOKIE,
            str(visitor_id),
            max_age=365 * 24 * 60 * 60,
            httponly=True,
            secure=request.is_secure or bool(os.environ.get("K_SERVICE")),
            samesite="Lax",
        )
    return response
