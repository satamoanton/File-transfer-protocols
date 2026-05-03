# Simple TFTP Client Implementation (RFC 1350)

# TFTP (Trivial File Transfer Protocol) - A simple file transfer protocol
# that operates over UDP.

# This implementation supports:
# - RRQ: Read request (download file from server)
# - WRQ: Write request (upload file to server)

# Key differences from FTP:
# - Uses UDP instead of TCP (connectionless)
# - No authentication
# - Simple 512-byte block transfers
# - No directory listing capability

import socket
import struct
import os
import sys


class TFTPClient:
    # A simple TFTP client implementation.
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
    MODE_MAIL = 'mail'  # Obsolete
    
    # Block size
    BLOCK_SIZE = 512
    
    def __init__(self, host, port=69, timeout=5, mode='octet'):
        # Initialize TFTP client.
        # Args:
        #     host (str): TFTP server hostname or IP address
        #     port (int): TFTP server port (default 69)
        #     timeout (int): Socket timeout in seconds
        #     mode (str): Transfer mode ('octet' for binary, 'netascii' for text)
        self.host = host
        self.port = port
        self.timeout = timeout
        self.mode = mode
        self.socket = None
        self.server_port = None
        
    def _create_socket(self):
        # Create and configure UDP socket.
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(self.timeout)
        return sock
    
    def _pack_rrq(self, filename, mode=None):
        # Pack Read Request packet.
        # Format: opcode (2) + filename (null-terminated) + mode (null-terminated)
        # Args:
        #     filename (str): File to read
        #     mode (str): Transfer mode
        # Returns:
        #     bytes: RRQ packet
        if mode is None:
            mode = self.mode
        
        packet = struct.pack('!H', self.RRQ)
        packet += filename.encode('utf-8') + b'\x00'
        packet += mode.encode('utf-8') + b'\x00'
        return packet
    
    def _pack_wrq(self, filename, mode=None):
        # Pack Write Request packet.
        # Format: opcode (2) + filename (null-terminated) + mode (null-terminated)
        # Args:
        #     filename (str): File to write
        #     mode (str): Transfer mode
        # Returns:
        #     bytes: WRQ packet
        if mode is None:
            mode = self.mode
        
        packet = struct.pack('!H', self.WRQ)
        packet += filename.encode('utf-8') + b'\x00'
        packet += mode.encode('utf-8') + b'\x00'
        return packet
    
    def _pack_ack(self, block_num):
        # Pack Acknowledgement packet.
        # Format: opcode (2) + block number (2)
        # Args:
        #     block_num (int): Block number to acknowledge
        # Returns:
        #     bytes: ACK packet
        return struct.pack('!HH', self.ACK, block_num)
    
    def _pack_data(self, block_num, data):
        # Pack Data packet.
        # Format: opcode (2) + block number (2) + data (0-512 bytes)
        # Args:
        #     block_num (int): Block number
        #     data (bytes): Data to send
        # Returns:
        #     bytes: DATA packet
        return struct.pack('!HH', self.DATA, block_num) + data
    
    def _unpack_packet(self, packet):
        # Unpack TFTP packet and return opcode and data.
        # Args:
        #     packet (bytes): Raw packet data
        # Returns:
        #     tuple: (opcode, block_num, data/error_msg) or (opcode, None, data)
        if len(packet) < 2:
            return None, None, None
        
        opcode = struct.unpack('!H', packet[:2])[0]
        
        if opcode == self.DATA:
            # DATA: opcode (2) + block (2) + data
            block_num = struct.unpack('!H', packet[2:4])[0]
            data = packet[4:]
            return opcode, block_num, data
        
        elif opcode == self.ACK:
            # ACK: opcode (2) + block (2)
            block_num = struct.unpack('!H', packet[2:4])[0]
            return opcode, block_num, None
        
        elif opcode == self.ERROR:
            # ERROR: opcode (2) + error_code (2) + error_msg
            error_code = struct.unpack('!H', packet[2:4])[0]
            error_msg = packet[4:].rstrip(b'\x00').decode('utf-8', errors='ignore')
            return opcode, error_code, error_msg
        
        else:
            return opcode, None, packet[2:]
    
    def read_file(self, remote_filename, local_filename=None):
        # Read (download) a file from TFTP server (RRQ).
        # Protocol flow:
        # 1. Send RRQ packet
        # 2. Receive DATA packets (block 1, 2, 3, ...)
        # 3. Send ACK for each DATA packet
        # 4. Stop when DATA packet is < 512 bytes
        # Args:
        #     remote_filename (str): Remote file to download
        #     local_filename (str): Local path to save file
        # Returns:
        #     bool: True if successful, False otherwise
        if local_filename is None:
            local_filename = remote_filename
        
        print(f"[*] Reading file from server: {remote_filename}")
        print(f"[*] Saving to: {local_filename}")
        
        try:
            # Create UDP socket
            self.socket = self._create_socket()
            
            # Send RRQ packet
            rrq_packet = self._pack_rrq(remote_filename, self.mode)
            print(f"[>>] Sending RRQ: {remote_filename}")
            self.socket.sendto(rrq_packet, (self.host, self.port))
            
            # Receive file data
            received_data = b''
            block_num = 0
            
            while True:
                try:
                    # Receive packet
                    packet, (server_host, server_port) = self.socket.recvfrom(516)
                    
                    # Store server port for subsequent packets (TFTP uses dynamic port)
                    if self.server_port is None:
                        self.server_port = server_port
                        print(f"[*] Server using port: {server_port}")
                    
                    # Unpack packet
                    opcode, block, data = self._unpack_packet(packet)
                    
                    if opcode == self.DATA:
                        block_num = block
                        print(f"[<<] DATA block {block}: {len(data)} bytes")
                        
                        # Accumulate data
                        received_data += data
                        
                        # Send ACK
                        ack_packet = self._pack_ack(block)
                        print(f"[>>] ACK block {block}")
                        self.socket.sendto(ack_packet, (self.host, server_port))
                        
                        # Check if this is the last block
                        if len(data) < self.BLOCK_SIZE:
                            print(f"[*] Transfer complete ({len(received_data)} bytes)")
                            break
                    
                    elif opcode == self.ERROR:
                        print(f"[Error] Server error {block}: {data}")
                        return False
                    
                except socket.timeout:
                    print(f"[Error] Timeout waiting for block {block_num + 1}")
                    return False
            
            # Write to local file
            try:
                with open(local_filename, 'wb') as f:
                    f.write(received_data)
                print(f"[Success] File saved: {local_filename}")
                return True
            except IOError as e:
                print(f"[Error] Failed to write file: {e}")
                return False
        
        except Exception as e:
            print(f"[Error] Read failed: {e}")
            return False
        
        finally:
            if self.socket:
                self.socket.close()
    
    def write_file(self, local_filename, remote_filename=None):
        # Write (upload) a file to TFTP server (WRQ).
        # Protocol flow:
        # 1. Send WRQ packet
        # 2. Receive ACK for block 0 (ready to receive)
        # 3. Send DATA packets with file data
        # 4. Receive ACK for each DATA packet
        # 5. Stop when sending < 512 bytes
        # Args:
        #     local_filename (str): Local file to upload
        #     remote_filename (str): Remote filename on server
        # Returns:
        #     bool: True if successful, False otherwise
        if remote_filename is None:
            remote_filename = local_filename
        
        print(f"[*] Writing file to server: {remote_filename}")
        print(f"[*] Reading from: {local_filename}")
        
        try:
            # Read local file
            try:
                with open(local_filename, 'rb') as f:
                    file_data = f.read()
                print(f"[*] File size: {len(file_data)} bytes")
            except IOError as e:
                print(f"[Error] Failed to read file: {e}")
                return False
            
            # Create UDP socket
            self.socket = self._create_socket()
            
            # Send WRQ packet
            wrq_packet = self._pack_wrq(remote_filename, self.mode)
            print(f"[>>] Sending WRQ: {remote_filename}")
            self.socket.sendto(wrq_packet, (self.host, self.port))
            
            # Wait for ACK to block 0 (server ready)
            try:
                packet, (server_host, server_port) = self.socket.recvfrom(516)
                self.server_port = server_port
                print(f"[*] Server using port: {server_port}")
                
                opcode, block, _ = self._unpack_packet(packet)
                if opcode != self.ACK or block != 0:
                    print(f"[Error] Expected ACK for block 0, got opcode {opcode} block {block}")
                    return False
                
                print(f"[<<] ACK block 0 (ready to send data)")
            
            except socket.timeout:
                print(f"[Error] Timeout waiting for ACK to WRQ")
                return False
            
            # Send file data in blocks
            block_num = 0
            offset = 0
            
            while True:
                # Read block from file
                block_data = file_data[offset:offset + self.BLOCK_SIZE]
                block_num += 1
                
                # Send DATA packet
                data_packet = self._pack_data(block_num, block_data)
                print(f"[>>] DATA block {block_num}: {len(block_data)} bytes")
                self.socket.sendto(data_packet, (self.host, server_port))
                
                # Wait for ACK
                try:
                    packet, _ = self.socket.recvfrom(516)
                    opcode, ack_block, _ = self._unpack_packet(packet)
                    
                    if opcode == self.ACK:
                        print(f"[<<] ACK block {ack_block}")
                    elif opcode == self.ERROR:
                        print(f"[Error] Server error: {_}")
                        return False
                
                except socket.timeout:
                    print(f"[Error] Timeout waiting for ACK to block {block_num}")
                    return False
                
                # Check if this was the last block
                if len(block_data) < self.BLOCK_SIZE:
                    print(f"[Success] Transfer complete ({block_num} blocks)")
                    return True
                
                offset += self.BLOCK_SIZE
        
        except Exception as e:
            print(f"[Error] Write failed: {e}")
            return False
        
        finally:
            if self.socket:
                self.socket.close()


def main():
    # Example usage of TFTP client.
    if len(sys.argv) < 2:
        print("Usage:")
        print("  Read:  python tftp_client.py read <server> <remote_file> [local_file]")
        print("  Write: python tftp_client.py write <server> <local_file> [remote_file]")
        print("\nExample:")
        print("  python tftp_client.py read localhost test.txt")
        print("  python tftp_client.py write localhost myfile.txt")
        return
    
    command = sys.argv[1]
    
    if command == 'read' and len(sys.argv) >= 4:
        server = sys.argv[2]
        remote_file = sys.argv[3]
        local_file = sys.argv[4] if len(sys.argv) > 4 else remote_file
        
        client = TFTPClient(server, 69)
        client.read_file(remote_file, local_file)
    
    elif command == 'write' and len(sys.argv) >= 4:
        server = sys.argv[2]
        local_file = sys.argv[3]
        remote_file = sys.argv[4] if len(sys.argv) > 4 else local_file
        
        client = TFTPClient(server, 69)
        client.write_file(local_file, remote_file)
    
    else:
        print(f"Invalid command: {command}")
        print("Use 'read' or 'write'")


if __name__ == '__main__':
    main()
