# Enhanced TFTP Server with Error Handling and Retransmission (RFC 1350)

# Implements:
# - Block number validation
# - Packet retransmission on wrong data blocks
# - Timeout-based retransmission for ACKs
# - Error packet handling
# - Packet capture logging

import socket
import struct
import os
import sys
import time
import threading
import logging
from pathlib import Path
from typing import Optional


class TFTPServerEnhanced:
    # Enhanced TFTP server with error handling and retransmission.
    
    # TFTP Operation codes
    RRQ = 1
    WRQ = 2
    DATA = 3
    ACK = 4
    ERROR = 5
    
    BLOCK_SIZE = 512
    TIMEOUT = 2  # seconds per attempt
    MAX_RETRIES = 3
    
    def __init__(self, host='0.0.0.0', port=69, directory='./tftp_files', log_packets=True):
        # Initialize enhanced TFTP server.
        self.host = host
        self.port = port
        self.directory = directory
        self.socket = None
        self.running = False
        self.log_packets = log_packets
        
        Path(self.directory).mkdir(parents=True, exist_ok=True)
        print(f"[*] Serving files from: {os.path.abspath(self.directory)}")
    
    def _setup_logger(self, client_id):
        # Setup logger for this client.
        logger = logging.getLogger(f'TFTP_Server_{client_id}')
        logger.setLevel(logging.DEBUG)
        
        if not logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter(f'[{client_id}] %(message)s')
            handler.setFormatter(formatter)
            logger.addHandler(handler)
        
        return logger
    
    def _log_packet(self, logger, direction, opcode, block_num=None, data_len=0, details=''):
        # Log packet.
        opcode_names = {1: 'RRQ', 2: 'WRQ', 3: 'DATA', 4: 'ACK', 5: 'ERROR'}
        op_name = opcode_names.get(opcode, f'UNKNOWN({opcode})')
        
        if block_num is not None:
            logger.debug(f"{direction} {op_name} block {block_num} ({data_len} bytes) {details}")
        else:
            logger.debug(f"{direction} {op_name} {details}")
    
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
        if len(packet) < 2:
            return None, None, None, None
        
        opcode = struct.unpack('!H', packet[:2])[0]
        
        if opcode in (self.RRQ, self.WRQ):
            data = packet[2:]
            parts = data.split(b'\x00')
            filename = parts[0].decode('utf-8', errors='ignore')
            mode = parts[1].decode('utf-8', errors='ignore') if len(parts) > 1 else 'octet'
            return opcode, None, filename, mode
        
        elif opcode == self.ACK:
            if len(packet) < 4:
                return opcode, None, None, None
            block_num = struct.unpack('!H', packet[2:4])[0]
            return opcode, block_num, None, None
        
        elif opcode == self.DATA:
            if len(packet) < 4:
                return opcode, None, None, None
            block_num = struct.unpack('!H', packet[2:4])[0]
            data = packet[4:]
            return opcode, block_num, data, None
        
        else:
            return opcode, None, packet[2:], None
    
    def _handle_rrq(self, filename, client_address, client_socket, logger):
        # Handle RRQ with error handling.
        logger.info(f"RRQ: {filename}")
        
        filepath = os.path.join(self.directory, filename)
        filepath = os.path.abspath(filepath)
        
        # Security check
        if not filepath.startswith(os.path.abspath(self.directory)):
            logger.error("Access violation")
            error_packet = self._pack_error(2, "Access violation")
            client_socket.sendto(error_packet, client_address)
            return
        
        # Check file exists
        if not os.path.isfile(filepath):
            logger.error("File not found")
            error_packet = self._pack_error(1, "File not found")
            client_socket.sendto(error_packet, client_address)
            return
        
        try:
            with open(filepath, 'rb') as f:
                file_data = f.read()
            
            logger.info(f"File size: {len(file_data)} bytes")
            
            block_num = 0
            offset = 0
            
            while True:
                block_data = file_data[offset:offset + self.BLOCK_SIZE]
                block_num += 1
                
                # Send DATA with retries
                ack_received = False
                for attempt in range(self.MAX_RETRIES):
                    try:
                        data_packet = self._pack_data(block_num, block_data)
                        client_socket.sendto(data_packet, client_address)
                        self._log_packet(logger, '>>SEND', self.DATA, block_num, len(block_data), "OK")
                        
                        # Wait for ACK
                        client_socket.settimeout(self.TIMEOUT)
                        packet, _ = client_socket.recvfrom(516)
                        
                        opcode, ack_block, _, _ = self._unpack_packet(packet)
                        
                        # Validate opcode
                        if opcode != self.ACK:
                            logger.warning(f"Attempt {attempt+1}: Got opcode {opcode}, expected ACK(4)")
                            self._log_packet(logger, '<<RECV', opcode, details=f"WRONG OPCODE (expected 4)")
                            continue
                        
                        # Validate block number
                        if ack_block != block_num:
                            logger.warning(f"Attempt {attempt+1}: Got ACK for block {ack_block}, expected {block_num}")
                            self._log_packet(logger, '<<RECV', self.ACK, ack_block, details=f"WRONG BLOCK (expected {block_num})")
                            continue
                        
                        self._log_packet(logger, '<<RECV', self.ACK, ack_block, details="OK")
                        ack_received = True
                        break
                    
                    except socket.timeout:
                        logger.warning(f"Attempt {attempt+1}/{self.MAX_RETRIES}: Timeout waiting for ACK to block {block_num}")
                        self._log_packet(logger, '<<TIMEOUT', self.ACK, block_num, details=f"timeout (attempt {attempt+1}/{self.MAX_RETRIES})")
                        continue
                
                if not ack_received:
                    logger.error(f"Failed to get ACK to block {block_num}")
                    return
                
                # Check if last block
                if len(block_data) < self.BLOCK_SIZE:
                    logger.info(f"Transfer complete: {block_num} blocks")
                    return
                
                offset += self.BLOCK_SIZE
        
        except Exception as e:
            logger.error(f"RRQ failed: {e}")
    
    def _handle_wrq(self, filename, client_address, client_socket, logger):
        # Handle WRQ with error handling.
        logger.info(f"WRQ: {filename}")
        
        filepath = os.path.join(self.directory, filename)
        filepath = os.path.abspath(filepath)
        
        # Security check
        if not filepath.startswith(os.path.abspath(self.directory)):
            logger.error("Access violation")
            error_packet = self._pack_error(2, "Access violation")
            client_socket.sendto(error_packet, client_address)
            return
        
        try:
            # Send ACK to block 0 (ready to receive)
            ack_packet = self._pack_ack(0)
            client_socket.sendto(ack_packet, client_address)
            self._log_packet(logger, '>>SEND', self.ACK, 0, details="ready")
            
            received_data = b''
            expected_block = 1
            
            while True:
                # Wait for DATA packet with retries
                data_received = None
                for attempt in range(self.MAX_RETRIES):
                    try:
                        client_socket.settimeout(self.TIMEOUT)
                        packet, _ = client_socket.recvfrom(516)
                        
                        opcode, block, data, _ = self._unpack_packet(packet)
                        
                        # Validate opcode
                        if opcode != self.DATA:
                            logger.warning(f"Attempt {attempt+1}: Got opcode {opcode}, expected DATA(3)")
                            self._log_packet(logger, '<<RECV', opcode, details=f"WRONG OPCODE (expected 3)")
                            
                            # Send ACK for expected block
                            ack = self._pack_ack(expected_block - 1)
                            client_socket.sendto(ack, client_address)
                            self._log_packet(logger, '>>RESEND', self.ACK, expected_block - 1, details="wrong opcode")
                            continue
                        
                        # Validate block number
                        if block != expected_block:
                            logger.warning(f"Attempt {attempt+1}: Got block {block}, expected {expected_block}")
                            self._log_packet(logger, '<<RECV', self.DATA, block, len(data), f"WRONG BLOCK (expected {expected_block})")
                            
                            # Send ACK for last successfully received block
                            ack = self._pack_ack(expected_block - 1)
                            client_socket.sendto(ack, client_address)
                            self._log_packet(logger, '>>RESEND', self.ACK, expected_block - 1, details="wrong block")
                            continue
                        
                        data_received = (opcode, block, data)
                        self._log_packet(logger, '<<RECV', self.DATA, block, len(data), "OK")
                        break
                    
                    except socket.timeout:
                        logger.warning(f"Attempt {attempt+1}/{self.MAX_RETRIES}: Timeout waiting for block {expected_block}")
                        self._log_packet(logger, '<<TIMEOUT', self.DATA, expected_block, details=f"timeout (attempt {attempt+1}/{self.MAX_RETRIES})")
                        
                        # Resend ACK for last successfully received block
                        ack = self._pack_ack(expected_block - 1)
                        client_socket.sendto(ack, client_address)
                        self._log_packet(logger, '>>RESEND', self.ACK, expected_block - 1, details="timeout")
                        continue
                
                if data_received is None:
                    logger.error(f"Failed to receive block {expected_block}")
                    return
                
                opcode, block, data = data_received
                received_data += data
                
                # Send ACK
                ack_packet = self._pack_ack(block)
                client_socket.sendto(ack_packet, client_address)
                self._log_packet(logger, '>>SEND', self.ACK, block, details="OK")
                
                # Check if last block
                if len(data) < self.BLOCK_SIZE:
                    logger.info(f"Transfer complete: {block} blocks")
                    break
                
                expected_block += 1
            
            # Write file
            os.makedirs(os.path.dirname(filepath), exist_ok=True)
            with open(filepath, 'wb') as f:
                f.write(received_data)
            
            logger.info(f"File saved: {filepath}")
        
        except Exception as e:
            logger.error(f"WRQ failed: {e}")
    
    def _handle_client(self, packet, client_address):
        # Handle client in separate thread.
        client_id = f"{client_address[0]}:{client_address[1]}"
        logger = self._setup_logger(client_id)
        
        client_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        
        try:
            opcode, _, filename, mode = self._unpack_packet(packet)
            
            if opcode == self.RRQ:
                self._handle_rrq(filename, client_address, client_socket, logger)
            elif opcode == self.WRQ:
                self._handle_wrq(filename, client_address, client_socket, logger)
        
        except Exception as e:
            logger.error(f"Exception: {e}")
        
        finally:
            client_socket.close()
    
    def start(self):
        # Start server.
        try:
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.socket.bind((self.host, self.port))
            self.socket.settimeout(1)
            
            self.running = True
            print(f"\n{'='*60}")
            print(f"TFTP Enhanced Server")
            print(f"Listen: {self.host}:{self.port}")
            print(f"Root: {os.path.abspath(self.directory)}")
            print(f"Error handling: Enabled")
            print(f"Retries: {self.MAX_RETRIES}, Timeout: {self.TIMEOUT}s")
            print(f"{'='*60}")
            print("Press Ctrl+C to stop\n")
            
            while self.running:
                try:
                    packet, client_address = self.socket.recvfrom(516)
                    
                    thread = threading.Thread(
                        target=self._handle_client,
                        args=(packet, client_address),
                        daemon=True
                    )
                    thread.start()
                
                except socket.timeout:
                    continue
        
        except Exception as e:
            print(f"[Error] {e}")
        
        finally:
            self.stop()
    
    def stop(self):
        # Stop server.
        self.running = False
        if self.socket:
            self.socket.close()
        print("[*] Server stopped")


def main():
    # Start server.
    import argparse
    
    parser = argparse.ArgumentParser(description='Enhanced TFTP Server')
    parser.add_argument('--host', default='0.0.0.0')
    parser.add_argument('--port', type=int, default=69)
    parser.add_argument('--dir', default='./tftp_files')
    
    args = parser.parse_args()
    
    server = TFTPServerEnhanced(host=args.host, port=args.port, directory=args.dir)
    
    try:
        server.start()
    except KeyboardInterrupt:
        print("\n[*] Shutting down...")
        server.stop()


if __name__ == '__main__':
    main()
