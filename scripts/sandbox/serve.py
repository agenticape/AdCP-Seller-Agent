"""Run the sandbox server on a dual-stack loopback socket.

Node resolves ``localhost`` to ``::1`` first. ``scripts/run_server.py`` binds
``ADCP_SALES_HOST`` (default ``0.0.0.0``), which is IPv4 only, so a client that
dials ``localhost`` never connects and MCP discovery and A2A both fail. Binding
``::`` with ``IPV6_V6ONLY`` off accepts ``::1`` and IPv4-mapped ``127.0.0.1``.
"""

from __future__ import annotations

import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.core.config import get_settings
from src.core.logging_config import uvicorn_logging_kwargs
from src.core.startup import initialize_application


def listen_socket(port: int) -> socket.socket:
    """A listening socket for *port* on ``::`` (dual-stack), or IPv4 if IPv6 is absent."""
    ipv6 = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
    try:
        ipv6.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        ipv6.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        ipv6.bind(("::", port))
    except OSError:
        ipv6.close()
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("0.0.0.0", port))
        print(f"IPv6 is unavailable; listening on 0.0.0.0:{port} only")
    else:
        sock = ipv6
        print(f"Listening on [::]:{port} (IPv4 and IPv6)")
    sock.listen(2048)
    return sock


def main() -> None:
    initialize_application()
    port = get_settings().runtime.adcp_sales_port
    sock = listen_socket(port)

    import uvicorn

    config = uvicorn.Config("src.app:app", **uvicorn_logging_kwargs())
    uvicorn.Server(config).run(sockets=[sock])


if __name__ == "__main__":
    main()
