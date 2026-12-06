"""Connect to an explicitly configured OIDC provider and PostgreSQL over loopback.

This is a staging integration harness, NOT a public deployment or login provider.
"""
import os
from .appointments_pg import PostgresAppointments
from .oidc import OIDCVerifier
from .pg_store import PostgresStore
from .http_api import create_oidc_pg_http_server


def main():
    if os.environ.get("ABC_ENV") != "OIDC_PG_LOOPBACK_INTEGRATION":
        raise SystemExit("Explicit OIDC_PG_LOOPBACK_INTEGRATION mode required")
    needed=["ABC_OIDC_ISSUER","ABC_OIDC_AUDIENCE","ABC_OIDC_JWKS_URI","ABC_PG_DSN"]
    missing=[k for k in needed if not os.environ.get(k)]
    if missing:
        raise SystemExit("Missing OIDC/PG configuration: "+", ".join(missing))
    verifier=OIDCVerifier(
        issuer=os.environ["ABC_OIDC_ISSUER"],
        audience=os.environ["ABC_OIDC_AUDIENCE"],
        jwks_uri=os.environ["ABC_OIDC_JWKS_URI"])
    store=PostgresStore(os.environ["ABC_PG_DSN"])
    port=int(os.environ.get("ABC_LISTEN_PORT","8767"))
    calendar_dsn=os.environ.get("ABC_CALENDAR_DSN")
    if calendar_dsn and calendar_dsn == store.dsn:
        raise SystemExit("Calendar requires a separate dedicated PostgreSQL login")
    calendar=PostgresAppointments(calendar_dsn) if calendar_dsn else None
    http=create_oidc_pg_http_server(store,verifier,host="127.0.0.1",port=port,appointments=calendar,
                                    calendar_workspace=os.environ.get("ABC_CALENDAR_WORKSPACE") == "1")
    try:
        print("ABC OIDC/Postgres loopback integration harness; NO public or client data",flush=True)
        http.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        http.server_close()

if __name__=="__main__":
    main()
