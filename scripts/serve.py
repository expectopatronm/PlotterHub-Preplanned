import argparse
import socket

import uvicorn


def dual_stack_socket(port: int) -> socket.socket:
    """Create one listening socket that accepts IPv4 and IPv6 clients."""
    sock = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
    sock.bind(("::", port))
    return sock


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=80)
    args = parser.parse_args()
    sock = dual_stack_socket(args.port)
    server = uvicorn.Server(uvicorn.Config("app.main:app"))
    server.run(sockets=[sock])


if __name__ == "__main__":
    main()
