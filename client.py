import socket
import sys

# Command line se server IP aur message lein (default 127.0.0.1)
SERVER_IP = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
MESSAGE = sys.argv[2] if len(sys.argv) > 2 else "Hello CompressHub Server!"
PORT = 9000

# TCP socket bana kar server se connect karein
client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
client_socket.connect((SERVER_IP, PORT))

# Message bhejein
client_socket.sendall(MESSAGE.encode("utf-8"))

# Server ka reply (LOCAL ya REMOTE) hasil karein
reply = client_socket.recv(1024).decode("utf-8")
print(f"Server Reply: {reply}")

client_socket.close()