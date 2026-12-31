"""Production-compatible single-process startup: python -m server."""

import uvicorn

from shared.config import Settings


def main():
    settings = Settings()
    uvicorn.run(
        "server.main:app",
        host=settings.server_bind_host,
        port=settings.server_port,
        workers=1,
        ws="websockets-sansio",
        ws_max_size=4096,
        ws_ping_interval=10,
        ws_ping_timeout=10,
        timeout_graceful_shutdown=10,
        forwarded_allow_ips=settings.forwarded_allow_ips,
        proxy_headers=True,
    )


if __name__ == "__main__":
    main()
