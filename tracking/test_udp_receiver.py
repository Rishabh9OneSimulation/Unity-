import socket
import json
import time

def start_udp_receiver(host="127.0.0.1", port=5005):
    """Real-time test receiver script to listen and print UDP 6DoF hand pose packets with zero buffer lag."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    except Exception:
        pass
    sock.bind((host, port))
    sock.setblocking(False)
    print(f"==================================================")
    print(f" Listening for 6DoF UDP Packets on {host}:{port} (Zero-Lag Mode)...")
    print(f" Press Ctrl+C to stop.")
    print(f"==================================================")

    try:
        count = 0
        last_print_time = 0.0

        while True:
            latest_data = None
            latest_addr = None

            # 1. Drain all pending queued packets in socket buffer to guarantee zero-lag real-time freshness
            while True:
                try:
                    data, addr = sock.recvfrom(65535)
                    latest_data = data
                    latest_addr = addr
                    count += 1
                except BlockingIOError:
                    break

            # 2. Print latest packet throttled at ~5 Hz (every 0.2s) without causing socket lag
            current_time = time.time()
            if latest_data is not None and (current_time - last_print_time >= 0.2):
                last_print_time = current_time
                payload_str = latest_data.decode("utf-8")
                try:
                    payload_json = json.loads(payload_str)
                    print(f"\n[Live Packet #{count} from {latest_addr[0]}:{latest_addr[1]}]")
                    print(json.dumps(payload_json, indent=2))
                except json.JSONDecodeError:
                    print(f"[Packet #{count}] Raw string: {payload_str}")

            time.sleep(0.01)

    except KeyboardInterrupt:
        print("\nStopping UDP Receiver...")
    finally:
        sock.close()

if __name__ == "__main__":
    start_udp_receiver()
