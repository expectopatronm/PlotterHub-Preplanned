import socket
import unittest

from scripts.serve import dual_stack_socket


class DualStackSocketTests(unittest.TestCase):
    def test_accepts_ipv4_and_ipv6(self):
        listener = dual_stack_socket(0)
        listener.listen(2)
        port = listener.getsockname()[1]
        try:
            for address in (("127.0.0.1", port), ("::1", port)):
                with socket.create_connection(address, timeout=2):
                    connection, _ = listener.accept()
                    connection.close()
        finally:
            listener.close()


if __name__ == "__main__":
    unittest.main()
