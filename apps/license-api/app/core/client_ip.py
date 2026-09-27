"""Client IP extraction shared by the license and admin endpoints.

TODO(security): the forwarding headers below are trusted unconditionally, so a
client that can reach the API without going through the gateway can forge the
address recorded in ``validation_logs`` -- which also defeats the multi-IP
anomaly detection on the dashboard. Once this is fixed, only honour
``X-Forwarded-For`` when the request actually came from the gateway.
"""

from fastapi import Request

UNKNOWN_IP = "unknown"


def get_client_ip(request: Request) -> str:
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    real_ip = request.headers.get("x-real-ip")
    if real_ip:
        return real_ip.strip()
    return request.client.host if request.client else UNKNOWN_IP