
# Simple TFTP Server Implementation (RFC 1350)

# TFTP (Trivial File Transfer Protocol) - A simple file transfer protocol
# that operates over UDP.

# This implementation supports:
# - RRQ: Read request (client downloads file from server)
# - WRQ: Write request (client uploads file to server)

# Key features:
# - Listens on UDP port 69
# - Creates new thread/socket for each client
# - Serves files from a configurable directory

import socket
import struct
import os
import sys
import threading
from pathlib import Path


class TFTPServer:
    # A simple TFTP server implementation.
    # Uses RFC 1350 specifications for TFTP protocol.
    
    # TFTP Operation codes
    RRQ = 1   # Read request
    WRQ = 2   # Write request
    DATA = 3  # Data packet
    ACK = 4   # Acknowledgement
    ERROR = 5 # Error packet
    
    # TFTP modes
    MODE_NETASCII = 'netascii'
    MODE_OCTET = 'octet'
    
    # Block size
    BLOCK_SIZE = 512
    
    # Error codes
    ERR_NOT_DEFINED = 0
    ERR_FILE_NOT_FOUND = 1
    ERR_ACCESS_VIOLATION = 2
    ERR_DISK_FULL = 3
    ERR_ILLEGAL_OPERATION = 4
    ERR_UNKNOWN_TID = 5
    ERR_FILE_EXISTS = 6
    ERR_NO_SUCH_USER = 7
    
    def __init__(self, host='0.0.0.0', port=69, directory='./tftp_files'):
        # Initialize TFTP server.
        # Args:
        #     host (str): Host to bind to
        #     port (int): Port to listen on (default 69)
        #     directory (str): Directory to serve files from
        self.host = host
        self.port = port
        self.directory = directory
        self.socket = None
        self.running = False
        
        # Create directory if it doesn't exist
        Path(self.directory).mkdir(parents=True, exist_ok=True)
        print(f"[*] Serving files from: {os.path.abspath(self.directory)}")
    
    def _pack_ack(self, block_num):
        # Pack ACK packet.
        return struct.pack('!HH', self.ACK, block_num)
    
    def _pack_data(self, block_num, data):
        # Pack DATA packet.
        return struct.pack('!HH', self.DATA, block_num) + data
    
    def _pack_error(self, error_code, error_msg):
        # Pack ERROR packet.
        packet = struct.pack('!HH', self.ERROR, error_code)
        packet += error_msg.encode('utf-8') + b'\x00'
        return packet
    
    def _unpack_packet(self, packet):
        # Unpack TFTP packet.
        # Returns:
        #     tuple: (opcode, block_num, filename_or_data, mode_or_none)
        if len(packet) < 2:
            return None, None, None, None
        
        opcode = struct.unpack('!H', packet[:2])[0]
        
        if opcode in (self.RRQ, self.WRQ):
            # RRQ/WRQ: opcode (2) + filename (null-terminated) + mode (null-terminated)
            data = packet[2:]
            parts = data.split(b'\x00')
            filename = parts[0].decode('utf-8', errors='ignore')
            mode = parts[1].decode('utf-8', errors='ignore') if len(parts) > 1 else self.MODE_OCTET
            return opcode, None, filename, mode
        
        elif opcode == self.ACK:
            # ACK: opcode (2) + block (2)
            block_num = struct.unpack('!H', packet[2:4])[0]
            return opcode, block_num, None, None
        
        elif opcode == self.DATA:
            # DATA: opcode (2) + block (2) + data (0-512)
            block_num = struct.unpack('!H', packet[2:4])[0]
            data = packet[4:]
            return opcode, block_num, data, None
        
        else:
            return opcode, None, packet[2:], None
    
    def _handle_rrq(self, filename, mode, client_address, client_socket):
        # Handle Read Request (RRQ) from client.
        # Args:
        #     filename (str): File requested by client
        #     mode (str): Transfer mode
        #     client_address (tuple): Client address (host, port)
        #     client_socket (socket): Socket for communication with client
        print(f"\n[RRQ] Client {client_address[0]}:{client_address[1]} requesting: {filename}")
        
        # Validate filename (prevent directory traversal)
        filepath = os.path.join(self.directory, filename)
        filepath = os.path.abspath(filepath)
        
        # Check if file is within allowed directory
        if not filepath.startswith(os.path.abspath(self.directory)):
            print(f"[Error] Access violation: {filename}")
            error_packet = self._pack_error(self.ERR_ACCESS_VIOLATION, "Access violation")
            client_socket.sendto(error_packet, client_address)
            return
        
        # Check if file exists
        if not os.path.exists(filepath):
            print(f"[Error] File not found: {filepath}")
            error_packet = self._pack_error(self.ERR_FILE_NOT_FOUND, "File not found")
            client_socket.sendto(error_packet, client_address)
            return
        
        # Check if file is readable
        if not os.path.isfile(filepath):
            print(f"[Error] Not a file: {filepath}")
            error_packet = self._pack_error(self.ERR_FILE_NOT_FOUND, "Not a file")
            client_socket.sendto(error_packet, client_address)
            return
        
        try:
            # Read file
            with open(filepath, 'rb') as f:
                file_data = f.read()
            print(f"[*] File size: {len(file_data)} bytes")
            
            # Send file in blocks
            block_num = 0
            offset = 0
            
            while True:
                # Extract block
                block_data = file_data[offset:offset + self.BLOCK_SIZE]
                block_num += 1
                
                # Send DATA packet
                data_packet = self._pack_data(block_num, block_data)
                print(f"[>>] DATA block {block_num}: {len(block_data)} bytes")
                client_socket.sendto(data_packet, client_address)
                
                # Wait for ACK
                try:
                    packet, _ = client_socket.recvfrom(516)
                    opcode, ack_block, _, _ = self._unpack_packet(packet)
                    
                    if opcode == self.ACK:
                        print(f"[<<] ACK block {ack_block}")
                    else:
                        print(f"[Error] Unexpected packet: opcode {opcode}")
                
                except socket.timeout:
                    print(f"[Error] Timeout waiting for ACK to block {block_num}")
                    return
                
                # Check if this was the last block
                if len(block_data) < self.BLOCK_SIZE:
                    print(f"[Success] Transfer complete ({block_num} blocks)")
                    return
                
                offset += self.BLOCK_SIZE
        
        except Exception as e:
            print(f"[Error] Failed to send file: {e}")
            error_packet = self._pack_error(self.ERR_NOT_DEFINED, str(e))
            client_socket.sendto(error_packet, client_address)
    
    def _handle_wrq(self, filename, mode, client_address, client_socket):
        # Handle Write Request (WRQ) from client.
        # Args:
        #     filename (str): File to be written by client
        #     mode (str): Transfer mode
        #     client_address (tuple): Client address (host, port)
        #     client_socket (socket): Socket for communication with client
        print(f"\n[WRQ] Client {client_address[0]}:{client_address[1]} writing: {filename}")
        
        # Validate filename (prevent directory traversal)
        filepath = os.path.join(self.directory, filename)
        filepath = os.path.abspath(filepath)
        
        # Check if file is within allowed directory
        if not filepath.startswith(os.path.abspath(self.directory)):
            print(f"[Error] Access violation: {filename}")
            error_packet = self._pack_error(self.ERR_ACCESS_VIOLATION, "Access violation")
            client_socket.sendto(error_packet, client_address)
            return
        
        # Check if file already exists (optional - could allow overwrite)
        # Uncomment below if you don't want to overwrite existing files
        # if os.path.exists(filepath):
        #     print(f"[Error] File already exists: {filepath}")
        #     error_packet = self._pack_error(self.ERR_FILE_EXISTS, "File already exists")
        #     client_socket.sendto(error_packet, client_address)
        #     return
        
        try:
            # Send ACK to block 0 (ready to receive)
            ack_packet = self._pack_ack(0)
            print(f"[>>] ACK block 0 (ready to receive)")
            client_socket.sendto(ack_packet, client_address)
            
            # Receive file blocks
            received_data = b''
            block_num = 0
            
            while True:
                try:
                    # Receive DATA packet
                    packet, _ = client_socket.recvfrom(516)
                    opcode, block, data, _ = self._unpack_packet(packet)
                    
                    if opcode == self.DATA:
                        block_num = block
                        print(f"[<<] DATA block {block}: {len(data)} bytes")
                        
                        # Accumulate data
                        received_data += data
                        
                        # Send ACK
                        ack_packet = self._pack_ack(block)
                        print(f"[>>] ACK block {block}")
                        client_socket.sendto(ack_packet, client_address)
                        
                        # Check if this is the last block
                        if len(data) < self.BLOCK_SIZE:
                            print(f"[Success] Transfer complete ({block_num} blocks)")
                            break
                    
                    else:
                        print(f"[Error] Unexpected packet: opcode {opcode}")
                        return
                
                except socket.timeout:
                    print(f"[Error] Timeout waiting for block {block_num + 1}")
                    return
            
            # Write file to disk
            # Create directory if needed
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            
            with open(filepath, 'wb') as f:
                f.write(received_data)
            
            print(f"[*] File saved: {filepath} ({len(received_data)} bytes)")
        
        except Exception as e:
            print(f"[Error] Failed to receive file: {e}")
            error_packet = self._pack_error(self.ERR_NOT_DEFINED, str(e))
            client_socket.sendto(error_packet, client_address)
    
    def _handle_client(self, packet, client_address):
        # Handle client request in a separate thread.
        # Args:
        #     packet (bytes): Initial packet from client
        #     client_address (tuple): Client address (host, port)
        # Create socket for this client
        client_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        client_socket.settimeout(10)  # 10 second timeout
        
        try:
            # Parse initial request
            opcode, _, filename, mode = self._unpack_packet(packet)
            
            if opcode == self.RRQ:
                self._handle_rrq(filename, mode, client_address, client_socket)
            
            elif opcode == self.WRQ:
                self._handle_wrq(filename, mode, client_address, client_socket)
            
            else:
                print(f"[Error] Unknown opcode: {opcode}")
        
        except Exception as e:
            print(f"[Error] Exception handling client: {e}")
        
        finally:
            client_socket.close()
    
    def start(self):
        # Start the TFTP server.
        try:
            # Create server socket
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.socket.bind((self.host, self.port))
            self.socket.settimeout(1)  # Non-blocking with timeout
            
            self.running = True
            print(f"\n{'='*60}")
            print(f"TFTP Server started")
            print(f"Listen address: {self.host}:{self.port}")
            print(f"Root directory: {os.path.abspath(self.directory)}")
            print(f"{'='*60}")
            print(f"Press Ctrl+C to stop\n")
            
            # Main server loop
            while self.running:
                try:
                    # Receive packet
                    packet, client_address = self.socket.recvfrom(516)
                    print(f"\n[*] Request from {client_address[0]}:{client_address[1]}")
                    
                    # Handle client in a separate thread
                    thread = threading.Thread(
                        target=self._handle_client,
                        args=(packet, client_address),
                        daemon=True
                    )
                    thread.start()
                
                except socket.timeout:
                    continue
        
        except Exception as e:
            print(f"[Error] Server error: {e}")
        
        finally:
            self.stop()
    
    def stop(self):
        # Stop the server.
        self.running = False
        if self.socket:
            self.socket.close()
        print(f"\n[*] TFTP server stopped")


def main():
    # Start the TFTP server.
    import argparse
    
    parser = argparse.ArgumentParser(description='Simple TFTP Server')
    parser.add_argument('--host', default='0.0.0.0', help='Host to bind to')
    parser.add_argument('--port', type=int, default=69, help='Port to listen on')
    parser.add_argument('--dir', default='./tftp_files', help='Directory to serve files from')
    
    args = parser.parse_args()
    
    server = TFTPServer(host=args.host, port=args.port, directory=args.dir)
    
    try:
        server.start()
    except KeyboardInterrupt:
        print("\n[*] Shutting down...")
        server.stop()


if __name__ == '__main__':
    main()
