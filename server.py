import socket
import sys

# Default host 0.0.0.0 hai, ya command line se IP pass kar sakte hain (e.g. python server.py 127.0.0.1)
HOST = sys.argv[1] if len(sys.argv) > 1 else "0.0.0.0"
PORT = 9000

# Server ka apna local IP pata lagane ke liye
def get_own_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
    except Exception:
        ip = "127.0.0.1"
    finally:
        s.close()
    return ip

SERVER_OWN_IP = get_own_ip()

# TCP socket banayein
server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
server_socket.bind((HOST, PORT))
server_socket.listen(5)

print(f"TCP Server chal raha hai -> {HOST}:{PORT} (Server IP: {SERVER_OWN_IP})")

while True:
    # Naye client ka intezar karein
    client_conn, client_addr = server_socket.accept()
    client_ip, client_port = client_addr
    print(f"Connected: {client_ip}:{client_port}")

    # Client ka message parhein
    message = client_conn.recv(1024).decode("utf-8")
    print(f"Message from {client_ip}:{client_port} -> {message}")

    # Check karein ke client LOCAL hai ya REMOTE
    if client_ip in ("127.0.0.1", SERVER_OWN_IP):
        reply = "LOCAL"
    else:
        reply = "REMOTE"

    # Client ko jawab bhejein aur connection band karein
    client_conn.sendall(reply.encode("utf-8"))
    client_conn.close()