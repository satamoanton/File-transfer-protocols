# TFTP Error Injection and Packet Capture

# Simulates network issues:
# - Random packet drops
# - Random delays
# - Packet corruption
# - Captures all packets for analysis

import socket
import struct
import random
import time
import threading
from typing import Tuple, Optional, List


class TFTPPacketCapture:
    # Captures and logs all TFTP packets.
    
    def __init__(self):
        self.packets = []
        self.lock = threading.Lock()
        self.start_time = time.time()
    
    def log_packet(self, direction: str, src_addr: Tuple, dst_addr: Tuple, 
                   data: bytes, opcode: int, block: Optional[int] = None, 
                   data_len: int = 0, note: str = ''):
        # Log a packet.
        with self.lock:
            elapsed = (time.time() - self.start_time) * 1000  # ms
            
            opcode_names = {1: 'RRQ', 2: 'WRQ', 3: 'DATA', 4: 'ACK', 5: 'ERROR'}
            op_name = opcode_names.get(opcode, f'OP({opcode})')
            
            packet_info = {
                'timestamp': elapsed,
                'direction': direction,
                'src': src_addr,
                'dst': dst_addr,
                'opcode': op_name,
                'block': block,
                'data_len': data_len,
                'note': note,
                'size': len(data)
            }
            self.packets.append(packet_info)
    
    def print_summary(self):
        # Print packet capture summary.
        print("\n" + "="*100)
        print("TFTP PACKET CAPTURE SUMMARY")
        print("="*100)
        print(f"{'Time(ms)':>10} {'Direction':>12} {'Opcode':>10} {'Block':>8} {'Size':>8} {'Note':<50}")
        print("-"*100)
        
        for pkt in self.packets:
            time_ms = f"{pkt['timestamp']:.1f}"
            direction = pkt['direction']
            opcode = pkt['opcode']
            block = str(pkt['block']) if pkt['block'] is not None else '-'
            size = str(pkt['size'])
            note = pkt['note']
            
            print(f"{time_ms:>10} {direction:>12} {opcode:>10} {block:>8} {size:>8} {note:<50}")
        
        print("="*100)
        print(f"Total packets: {len(self.packets)}")
        
        # Count by opcode
        opcodes = {}
        for pkt in self.packets:
            op = pkt['opcode']
            opcodes[op] = opcodes.get(op, 0) + 1
        
        print("\nPacket breakdown:")
        for op, count in sorted(opcodes.items()):
            print(f"  {op}: {count}")


class TFTPErrorInjector:
    # Injects errors into TFTP traffic.
    # Simulates:
    # - Random packet drops
    # - Random delays
    # - Packet corruption
    
    def __init__(self, drop_rate=0.1, delay_rate=0.2, delay_ms=100):
        # Initialize error injector.
        # Args:
        #     drop_rate: Probability of dropping packet (0.0-1.0)
        #     delay_rate: Probability of delaying packet (0.0-1.0)
        #     delay_ms: Delay in milliseconds
        self.drop_rate = drop_rate
        self.delay_rate = delay_rate
        self.delay_ms = delay_ms
        self.capture = TFTPPacketCapture()
    
    def inject_error(self, data: bytes, direction: str) -> Tuple[Optional[bytes], str]:
        # Inject errors and return modified packet.
        # Returns:
        #     Tuple of (data or None if dropped, note)
        note = ''
        
        # Decide on action
        drop = random.random() < self.drop_rate
        delay = random.random() < self.delay_rate
        
        if drop:
            note = 'DROPPED'
            return None, note
        
        if delay:
            time.sleep(self.delay_ms / 1000.0)
            note = f'DELAYED {self.delay_ms}ms'
        
        # Could corrupt packet here
        # For now, just return unchanged
        
        return data, note
    
    def get_capture(self) -> TFTPPacketCapture:
        # Get packet capture.
        return self.capture


class TFTPRelayProxy:
    # Relay proxy that sits between client and server.
    # Captures packets and can inject errors.
    
    def __init__(self, local_port=6969, server_host='localhost', server_port=69, 
                 drop_rate=0.0, delay_rate=0.0, delay_ms=0):
        # Initialize relay proxy.
        # Args:
        #     local_port: Port to listen on
        #     server_host: Real TFTP server host
        #     server_port: Real TFTP server port
        #     drop_rate: Packet drop rate (0.0-1.0)
        #     delay_rate: Packet delay rate (0.0-1.0)
        #     delay_ms: Delay amount in ms
        self.local_port = local_port
        self.server_host = server_host
        self.server_port = server_port
        self.error_injector = TFTPErrorInjector(drop_rate, delay_rate, delay_ms)
        self.socket = None
        self.running = False
        self.sessions = {}
    
    def _get_opcode(self, data: bytes) -> int:
        # Extract opcode from TFTP packet.
        if len(data) >= 2:
            return struct.unpack('!H', data[:2])[0]
        return 0
    
    def _get_block(self, data: bytes) -> Optional[int]:
        # Extract block number from TFTP packet.
        opcode = self._get_opcode(data)
        if opcode in (3, 4) and len(data) >= 4:
            return struct.unpack('!H', data[2:4])[0]
        return None
    
    def _log_packet(self, direction: str, src: Tuple, dst: Tuple, 
                    data: bytes, note: str = ''):
        # Log packet to capture.
        opcode = self._get_opcode(data)
        block = self._get_block(data)
        self.error_injector.capture.log_packet(
            direction, src, dst, data, opcode, block, len(data), note
        )
    
    def start(self):
        # Start proxy.
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.socket.bind(('0.0.0.0', self.local_port))
            self.socket.settimeout(1)
            
            self.running = True
            print(f"\n{'='*60}")
            print(f"TFTP Relay Proxy")
            print(f"Listen: 0.0.0.0:{self.local_port}")
            print(f"Forward to: {self.server_host}:{self.server_port}")
            print(f"Drop rate: {self.error_injector.drop_rate*100:.1f}%")
            print(f"Delay rate: {self.error_injector.delay_rate*100:.1f}% ({self.error_injector.delay_ms}ms)")
            print(f"{'='*60}\n")
            
            while self.running:
                try:
                    data, client_addr = self.socket.recvfrom(516)
                    
                    # Log incoming packet
                    self._log_packet('CLIENT→PROXY', client_addr, ('proxy', self.local_port), data, '')
                    
                    # Inject errors
                    modified_data, error_note = self.error_injector.inject_error(data, 'C2S')
                    
                    if modified_data is None:
                        self._log_packet('CLIENT→PROXY', client_addr, ('proxy', self.local_port), data, error_note)
                        continue
                    
                    # Forward to server
                    self._log_packet('PROXY→SERVER', client_addr, (self.server_host, self.server_port), 
                                   modified_data, error_note if error_note else '')
                    
                    thread = threading.Thread(
                        target=self._relay_to_server,
                        args=(modified_data, client_addr),
                        daemon=True
                    )
                    thread.start()
                
                except socket.timeout:
                    continue
        
        except Exception as e:
            print(f"[Error] {e}")
        
        finally:
            self.stop()
    
    def _relay_to_server(self, data: bytes, client_addr: Tuple):
        # Relay packet to server and response back.
        try:
            server_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            server_sock.settimeout(5)
            
            # Send to server
            server_sock.sendto(data, (self.server_host, self.server_port))
            
            # Receive response
            response, _ = server_sock.recvfrom(516)
            
            # Log response
            self._log_packet('SERVER→PROXY', (self.server_host, self.server_port), 
                           client_addr, response, '')
            
            # Inject errors on response
            modified_response, error_note = self.error_injector.inject_error(response, 'S2C')
            
            if modified_response is None:
                self._log_packet('SERVER→PROXY', (self.server_host, self.server_port), 
                               client_addr, response, error_note)
            else:
                self._log_packet('PROXY→CLIENT', (self.server_host, self.server_port), 
                               client_addr, modified_response, error_note if error_note else '')
                
                # Send back to client
                self.socket.sendto(modified_response, client_addr)
        
        except socket.timeout:
            pass
        except Exception as e:
            pass
        finally:
            server_sock.close()
    
    def stop(self):
        # Stop proxy.
        self.running = False
        if self.socket:
            self.socket.close()
        print("\n[*] Proxy stopped")
    
    def get_capture(self) -> TFTPPacketCapture:
        # Get packet capture.
        return self.error_injector.capture


def main():
    # Run proxy.
    import argparse
    
    parser = argparse.ArgumentParser(description='TFTP Relay Proxy with Error Injection')
    parser.add_argument('--local-port', type=int, default=6969, help='Local port to listen on')
    parser.add_argument('--server-host', default='localhost', help='Real server host')
    parser.add_argument('--server-port', type=int, default=69, help='Real server port')
    parser.add_argument('--drop', type=float, default=0.1, help='Packet drop rate (0.0-1.0)')
    parser.add_argument('--delay', type=float, default=0.2, help='Packet delay rate (0.0-1.0)')
    parser.add_argument('--delay-ms', type=int, default=500, help='Delay amount (ms)')
    
    args = parser.parse_args()
    
    proxy = TFTPRelayProxy(
        local_port=args.local_port,
        server_host=args.server_host,
        server_port=args.server_port,
        drop_rate=args.drop,
        delay_rate=args.delay,
        delay_ms=args.delay_ms
    )
    
    try:
        proxy.start()
    except KeyboardInterrupt:
        print("\n[*] Shutting down...")
        proxy.get_capture().print_summary()


if __name__ == '__main__':
    main()
