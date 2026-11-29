import atexit
import ipaddress
import os

import maxminddb
from flask import current_app, request


def init_geolocation(app):
    path = os.environ.get("GEOIP_DATABASE_PATH")
    if not path:
        app.logger.warning("GEOIP_DATABASE_PATH is unset; visit locations will be unknown.")
        return
    reader = maxminddb.open_database(path)
    app.extensions["geoip"] = reader
    atexit.register(reader.close)


def visit_location():
    reader = current_app.extensions.get("geoip")
    if reader is None:
        return None, None, None
    raw_ip = (
        request.headers.get("X-Visitor-IP", "")
        if os.environ.get("TRUST_VISITOR_PROXY") == "1"
        else request.remote_addr
    )
    try:
        address = ipaddress.ip_address(raw_ip or "")
        if not address.is_global:
            return None, None, None
        record = reader.get(str(address)) or {}
        country = record.get("country", {}).get("iso_code")
        subdivisions = record.get("subdivisions") or []
        region = subdivisions[0].get("iso_code") if subdivisions else None
        region_name = subdivisions[0].get("names", {}).get("en") if subdivisions else None
        return country, region, region_name[:200] if region_name else None
    except (ValueError, maxminddb.InvalidDatabaseError):
        current_app.logger.warning("Visit location lookup failed.")
        return None, None, None
