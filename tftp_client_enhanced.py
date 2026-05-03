# Enhanced TFTP Client with Error Handling and Retransmission (RFC 1350)

# Implements:
# - Block number validation
# - Packet retransmission on wrong acknowledgement
# - Timeout-based retransmission
# - Error packet handling
# - Packet capture logging

import socket
import struct
import os
import sys
import time
import logging
from typing import Tuple, Optional


class TFTPClientEnhanced:
    # Enhanced TFTP client with error handling and retransmission.
    
    # TFTP Operation codes
    RRQ = 1   # Read request
    WRQ = 2   # Write request
    DATA = 3  # Data packet
    ACK = 4   # Acknowledgement
    ERROR = 5 # Error packet
    
    BLOCK_SIZE = 512
    TIMEOUT = 2  # seconds per attempt
    MAX_RETRIES = 3
    
    def __init__(self, host, port=69, timeout=2, max_retries=3, mode='octet', log_packets=True):
        # Initialize enhanced TFTP client.
        # Args:
        #     host (str): Server hostname/IP
        #     port (int): Server port
        #     timeout (int): Socket timeout
        #     max_retries (int): Max retransmission attempts
        #     mode (str): Transfer mode
        #     log_packets (bool): Log all packets sent/received
        self.host = host
        self.port = port
        self.timeout = timeout
        self.max_retries = max_retries
        self.mode = mode
        self.socket = None
        self.server_port = None
        
        # Setup logging
        self.logger = self._setup_logger(log_packets)
        self.packet_log = []
    
    def _setup_logger(self, log_packets):
        # Setup logging for packets.
        logger = logging.getLogger(f'TFTP_Client_{id(self)}')
        logger.setLevel(logging.DEBUG)
        
        if not logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter('[%(levelname)s] %(message)s')
            handler.setFormatter(formatter)
            logger.addHandler(handler)
        
        return logger
    
    def _log_packet(self, direction, opcode, block_num=None, data_len=0, details=''):
        # Log packet for capture.
        opcode_names = {1: 'RRQ', 2: 'WRQ', 3: 'DATA', 4: 'ACK', 5: 'ERROR'}
        op_name = opcode_names.get(opcode, f'UNKNOWN({opcode})')
        
        timestamp = time.time()
        packet_info = {
            'timestamp': timestamp,
            'direction': direction,
            'opcode': opcode,
            'name': op_name,
            'block_num': block_num,
            'data_len': data_len,
            'details': details
        }
        self.packet_log.append(packet_info)
        
        if block_num is not None:
            self.logger.debug(f"{direction} {op_name} block {block_num} ({data_len} bytes) {details}")
        else:
            self.logger.debug(f"{direction} {op_name} {details}")
    
    def _create_socket(self):
        # Create UDP socket.
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(self.timeout)
        return sock
    
    def _pack_rrq(self, filename, mode=None):
        # Pack RRQ packet.
        if mode is None:
            mode = self.mode
        packet = struct.pack('!H', self.RRQ)
        packet += filename.encode('utf-8') + b'\x00'
        packet += mode.encode('utf-8') + b'\x00'
        return packet
    
    def _pack_wrq(self, filename, mode=None):
        # Pack WRQ packet.
        if mode is None:
            mode = self.mode
        packet = struct.pack('!H', self.WRQ)
        packet += filename.encode('utf-8') + b'\x00'
        packet += mode.encode('utf-8') + b'\x00'
        return packet
    
    def _pack_ack(self, block_num):
        # Pack ACK packet.
        return struct.pack('!HH', self.ACK, block_num)
    
    def _pack_data(self, block_num, data):
        # Pack DATA packet.
        return struct.pack('!HH', self.DATA, block_num) + data
    
    def _unpack_packet(self, packet):
        # Unpack TFTP packet.
        if len(packet) < 2:
            return None, None, None, None
        
        opcode = struct.unpack('!H', packet[:2])[0]
        
        if opcode == self.DATA:
            if len(packet) < 4:
                return opcode, None, None, None
            block_num = struct.unpack('!H', packet[2:4])[0]
            data = packet[4:]
            return opcode, block_num, data, None
        
        elif opcode == self.ACK:
            if len(packet) < 4:
                return opcode, None, None, None
            block_num = struct.unpack('!H', packet[2:4])[0]
            return opcode, block_num, None, None
        
        elif opcode == self.ERROR:
            if len(packet) < 4:
                return opcode, None, None, None
            error_code = struct.unpack('!H', packet[2:4])[0]
            error_msg = packet[4:].rstrip(b'\x00').decode('utf-8', errors='ignore')
            return opcode, error_code, None, error_msg
        
        else:
            return opcode, None, packet[2:], None
    
    def read_file(self, remote_filename, local_filename=None):
        # Read file from server with error handling and retransmission.
        if local_filename is None:
            local_filename = remote_filename
        
        self.logger.info(f"Reading {remote_filename} from {self.host}:{self.port}")
        self._log_packet('>>SEND', self.RRQ, details=f"filename={remote_filename}")
        
        try:
            self.socket = self._create_socket()
            
            # Send RRQ
            rrq_packet = self._pack_rrq(remote_filename, self.mode)
            self.socket.sendto(rrq_packet, (self.host, self.port))
            
            received_data = b''
            expected_block = 1
            
            while True:
                # Receive DATA packet with retries
                data_packet = None
                for attempt in range(self.max_retries):
                    try:
                        packet, (server_host, server_port) = self.socket.recvfrom(516)
                        
                        if self.server_port is None:
                            self.server_port = server_port
                            self.logger.info(f"Server port: {server_port}")
                        
                        opcode, block, data, error_msg = self._unpack_packet(packet)
                        
                        # Validate opcode
                        if opcode != self.DATA:
                            self.logger.warning(f"Attempt {attempt+1}: Got opcode {opcode}, expected DATA(3)")
                            self._log_packet('<<RECV', opcode, details=f"WRONG OPCODE (expected 3)")
                            continue
                        
                        # Validate block number
                        if block != expected_block:
                            self.logger.warning(f"Attempt {attempt+1}: Got block {block}, expected {expected_block}")
                            self._log_packet('<<RECV', self.DATA, block, len(data), f"WRONG BLOCK (expected {expected_block})")
                            
                            # Send ACK for expected block (not received one)
                            self.logger.info(f"Resending ACK for block {expected_block}")
                            ack = self._pack_ack(expected_block)
                            self.socket.sendto(ack, (self.host, server_port))
                            self._log_packet('>>RESEND', self.ACK, expected_block, details="wrong block received")
                            continue
                        
                        data_packet = (opcode, block, data, error_msg)
                        self._log_packet('<<RECV', self.DATA, block, len(data), "OK")
                        break
                    
                    except socket.timeout:
                        self.logger.warning(f"Attempt {attempt+1}/{self.max_retries}: Timeout waiting for block {expected_block}")
                        self._log_packet('<<TIMEOUT', self.DATA, expected_block, details=f"timeout (attempt {attempt+1}/{self.max_retries})")
                        continue
                
                if data_packet is None:
                    self.logger.error(f"Failed to receive block {expected_block} after {self.max_retries} attempts")
                    return False
                
                opcode, block, data, _ = data_packet
                received_data += data
                
                # Send ACK
                ack_packet = self._pack_ack(block)
                self.socket.sendto(ack_packet, (self.host, self.server_port))
                self._log_packet('>>SEND', self.ACK, block, details="OK")
                
                # Check if last block
                if len(data) < self.BLOCK_SIZE:
                    self.logger.info(f"Transfer complete: {len(received_data)} bytes, {block} blocks")
                    break
                
                expected_block += 1
            
            # Write file
            with open(local_filename, 'wb') as f:
                f.write(received_data)
            
            self.logger.info(f"File saved: {local_filename}")
            return True
        
        except Exception as e:
            self.logger.error(f"Read failed: {e}")
            return False
        
        finally:
            if self.socket:
                self.socket.close()
    
    def write_file(self, local_filename, remote_filename=None):
        # Write file to server with error handling and retransmission.
        if remote_filename is None:
            remote_filename = local_filename
        
        self.logger.info(f"Writing {remote_filename} to {self.host}:{self.port}")
        
        try:
            # Read file
            with open(local_filename, 'rb') as f:
                file_data = f.read()
            
            self.logger.info(f"File size: {len(file_data)} bytes")
            self._log_packet('>>SEND', self.WRQ, details=f"filename={remote_filename}")
            
            self.socket = self._create_socket()
            
            # Send WRQ
            wrq_packet = self._pack_wrq(remote_filename, self.mode)
            self.socket.sendto(wrq_packet, (self.host, self.port))
            
            # Wait for ACK to block 0 (server ready)
            ack_packet = None
            for attempt in range(self.max_retries):
                try:
                    packet, (server_host, server_port) = self.socket.recvfrom(516)
                    self.server_port = server_port
                    self.logger.info(f"Server port: {server_port}")
                    
                    opcode, block, _, _ = self._unpack_packet(packet)
                    
                    # Validate opcode
                    if opcode != self.ACK:
                        self.logger.warning(f"Attempt {attempt+1}: Got opcode {opcode}, expected ACK(4)")
                        self._log_packet('<<RECV', opcode, details=f"WRONG OPCODE (expected 4)")
                        continue
                    
                    # Validate block number
                    if block != 0:
                        self.logger.warning(f"Attempt {attempt+1}: Got ACK for block {block}, expected 0")
                        self._log_packet('<<RECV', self.ACK, block, details=f"WRONG BLOCK (expected 0)")
                        continue
                    
                    ack_packet = (opcode, block)
                    self._log_packet('<<RECV', self.ACK, 0, details="ready")
                    break
                
                except socket.timeout:
                    self.logger.warning(f"Attempt {attempt+1}/{self.max_retries}: Timeout waiting for ACK to WRQ")
                    self._log_packet('<<TIMEOUT', self.ACK, 0, details=f"timeout (attempt {attempt+1}/{self.max_retries})")
                    continue
            
            if ack_packet is None:
                self.logger.error(f"Failed to get ACK to WRQ after {self.max_retries} attempts")
                return False
            
            # Send file blocks
            block_num = 0
            offset = 0
            
            while True:
                block_data = file_data[offset:offset + self.BLOCK_SIZE]
                block_num += 1
                
                # Send DATA with retries
                ack_received = False
                for attempt in range(self.max_retries):
                    try:
                        data_packet = self._pack_data(block_num, block_data)
                        self.socket.sendto(data_packet, (self.host, self.server_port))
                        self._log_packet('>>SEND', self.DATA, block_num, len(block_data), details="OK")
                        
                        # Wait for ACK
                        packet, _ = self.socket.recvfrom(516)
                        opcode, ack_block, _, _ = self._unpack_packet(packet)
                        
                        # Validate opcode
                        if opcode != self.ACK:
                            self.logger.warning(f"Attempt {attempt+1}: Got opcode {opcode}, expected ACK(4)")
                            self._log_packet('<<RECV', opcode, details=f"WRONG OPCODE (expected 4)")
                            continue
                        
                        # Validate block number
                        if ack_block != block_num:
                            self.logger.warning(f"Attempt {attempt+1}: Got ACK for block {ack_block}, expected {block_num}")
                            self._log_packet('<<RECV', self.ACK, ack_block, details=f"WRONG BLOCK (expected {block_num})")
                            continue
                        
                        self._log_packet('<<RECV', self.ACK, ack_block, details="OK")
                        ack_received = True
                        break
                    
                    except socket.timeout:
                        self.logger.warning(f"Attempt {attempt+1}/{self.max_retries}: Timeout waiting for ACK to block {block_num}")
                        self._log_packet('<<TIMEOUT', self.ACK, block_num, details=f"timeout (attempt {attempt+1}/{self.max_retries})")
                        continue
                
                if not ack_received:
                    self.logger.error(f"Failed to get ACK to block {block_num} after {self.max_retries} attempts")
                    return False
                
                # Check if last block
                if len(block_data) < self.BLOCK_SIZE:
                    self.logger.info(f"Transfer complete: {block_num} blocks")
                    return True
                
                offset += self.BLOCK_SIZE
        
        except Exception as e:
            self.logger.error(f"Write failed: {e}")
            return False
        
        finally:
            if self.socket:
                self.socket.close()
    
    def get_packet_log(self):
        # Return packet log for analysis.
        return self.packet_log
    
    def print_packet_capture(self):
        # Print packet capture summary.
        print("\n" + "="*80)
        print("TFTP PACKET CAPTURE (Client)")
        print("="*80)
        print(f"{'Time':>8} {'Direction':>10} {'Opcode':>10} {'Block':>8} {'Data Len':>10} {'Details':<40}")
        print("-"*80)
        
        start_time = self.packet_log[0]['timestamp'] if self.packet_log else 0
        
        for pkt in self.packet_log:
            elapsed = (pkt['timestamp'] - start_time) * 1000  # ms
            direction = pkt['direction']
            opcode = pkt['name']
            block = pkt['block_num'] if pkt['block_num'] is not None else '-'
            data_len = pkt['data_len'] if pkt['data_len'] > 0 else '-'
            details = pkt['details']
            
            print(f"{elapsed:8.1f}ms {direction:>10} {opcode:>10} {str(block):>8} {str(data_len):>10} {details:<40}")
        
        print("="*80)


def main():
    # Usage example.
    if len(sys.argv) < 2:
        print("Usage: python tftp_client_enhanced.py <read|write> <server> <remote> [local]")
        return
    
    command = sys.argv[1]
    server = sys.argv[2] if len(sys.argv) > 2 else 'localhost'
    
    client = TFTPClientEnhanced(server, log_packets=True)
    
    if command == 'read' and len(sys.argv) >= 4:
        remote = sys.argv[3]
        local = sys.argv[4] if len(sys.argv) > 4 else remote
        client.read_file(remote, local)
    elif command == 'write' and len(sys.argv) >= 4:
        local = sys.argv[3]
        remote = sys.argv[4] if len(sys.argv) > 4 else local
        client.write_file(local, remote)
    
    client.print_packet_capture()


if __name__ == '__main__':
    main()
