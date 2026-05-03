# Simple FTP Client Implementation (RFC 959)

# This module implements a basic FTP client that supports:
# - USER: Authentication with username
# - PASS: Authentication with password
# - QUIT: Disconnect from server
# - PASV: Passive mode (EPSV support can be added)
# - RETR: Retrieve a file from server
# - LIST: List directory contents

# Key concept: 
# - Control connection: Used for commands and responses (persistent)
# - Data connection: Created for each data transfer (RETR, LIST, etc.)

import socket
import sys
import os


class FTPClient:
    # A simple FTP client that communicates with an FTP server.
    # Uses RFC 959 specifications for FTP protocol.
    def __init__(self, host, port=21, timeout=5):
        # Initialize FTP client.
        # Args:
        #     host (str): FTP server hostname or IP address
        #     port (int): FTP server control port (default 21)
        #     timeout (int): Socket timeout in seconds
        self.host = host
        self.port = port
        self.timeout = timeout
        self.control_socket = None
        self.data_socket = None
        self.logged_in = False
        
    def connect(self):
        # Establish control connection to FTP server.
        # Returns:
        #     tuple: (response_code, response_message)
        try:
            self.control_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.control_socket.settimeout(self.timeout)
            self.control_socket.connect((self.host, self.port))
            
            # Receive welcome message from server
            response = self._receive_response()
            print(f"[Connected] {response}")
            return response
        except socket.error as e:
            print(f"[Error] Failed to connect to {self.host}:{self.port} - {e}")
            self.control_socket = None
            return None
    
    def _send_command(self, command):
        # Send a command to the FTP server via control connection.
        # Args:
        #     command (str): FTP command to send
        # Returns:
        #     str: Response from server
        if not self.control_socket:
            raise ConnectionError("Not connected to FTP server")
        
        try:
            # Add CRLF as per RFC 959
            command_bytes = (command + '\r\n').encode('utf-8')
            self.control_socket.sendall(command_bytes)
            print(f"[>>] {command}")
            
            # Receive response
            response = self._receive_response()
            return response
        except socket.error as e:
            print(f"[Error] Failed to send command: {e}")
            return None
    
    def _receive_response(self):
        # Receive response from FTP server.
        # FTP responses are single or multi-line:
        # - Single line: "CODE message"
        # - Multi-line: "CODE-message\r\n...CODE message"
        # Returns:
        #     str: Complete response from server
        response = b''
        try:
            while True:
                chunk = self.control_socket.recv(1024)
                if not chunk:
                    break
                response += chunk
                
                # Check if we have a complete response
                # Response ends with CRLF
                if response.endswith(b'\r\n'):
                    break
                    
        except socket.timeout:
            pass
        except socket.error as e:
            print(f"[Error] Failed to receive response: {e}")
            return None
        
        response_str = response.decode('utf-8', errors='ignore').strip()
        print(f"[<<] {response_str}")
        return response_str
    
    def _parse_response(self, response):
        # Parse FTP response code and message.
        # Args:
        #     response (str): Response from server
        # Returns:
        #     tuple: (code, message)
        if not response or len(response) < 3:
            return None, response
        
        try:
            code = int(response[:3])
            message = response[4:] if len(response) > 3 else ''
            return code, message
        except ValueError:
            return None, response
    
    def user(self, username):
        # Send USER command to authenticate with username.
        # Args:
        #     username (str): Username for FTP server 
        # Returns:
        #     bool: True if successful (expecting 331 code)
        response = self._send_command(f'USER {username}')
        if response:
            code, msg = self._parse_response(response)
            # 331: User name okay, need password
            return code in [331, 230]
        return False
    
    def password(self, password):
        # Send PASS command to authenticate with password.
        # Args:
        #     password (str): Password for FTP server 
        # Returns:
        #     bool: True if login successful (expecting 230 code)
        response = self._send_command(f'PASS {password}')
        if response:
            code, msg = self._parse_response(response)
            # 230: User logged in
            if code == 230:
                self.logged_in = True
                return True
        return False
    
    def _parse_passive_mode(self, response):
        # Parse PASV response to extract IP and port for data connection.
        # PASV response format: "227 Entering Passive Mode (h1,h2,h3,h4,p1,p2)"
        # Where:
        # - h1.h2.h3.h4 = IP address
        # - p1*256 + p2 = port
        # Args:
        #     response (str): PASV response from server
        # Returns:
        #     tuple: (host, port) or (None, None) if parsing fails
        try:
            # Extract numbers from response
            import re
            match = re.search(r'\((\d+),(\d+),(\d+),(\d+),(\d+),(\d+)\)', response)
            if match:
                h1, h2, h3, h4, p1, p2 = map(int, match.groups())
                host = f"{h1}.{h2}.{h3}.{h4}"
                port = p1 * 256 + p2
                return host, port
        except Exception as e:
            print(f"[Error] Failed to parse PASV response: {e}")
        
        return None, None
    
    def pasv(self):
        # Enter passive mode for data transfer.
        # In passive mode, the server tells the client which port to connect to
        # for data transfer.
        # Returns:
        #     tuple: (host, port) for data connection or (None, None) on failure
        response = self._send_command('PASV')
        if response:
            code, msg = self._parse_response(response)
            # 227: Entering Passive Mode
            if code == 227:
                host, port = self._parse_passive_mode(response)
                return host, port
        return None, None
    
    def _connect_data_socket(self, host, port):
        # Create data connection socket to specified host and port.
        # Args:
        #     host (str): Data server host
        #     port (int): Data server port
        # Returns:
        #     socket: Connected socket or None on failure
        try:
            data_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            data_sock.settimeout(self.timeout)
            data_sock.connect((host, port))
            return data_sock
        except socket.error as e:
            print(f"[Error] Failed to connect data socket: {e}")
            return None
    
    def list(self, path=''):
        # List directory contents on the remote server.
        # Uses PASV mode to establish data connection.
        # Args:
        #     path (str): Remote path to list (empty for current directory)
        # Returns:
        #     str: Directory listing or None on failure
        # Enter passive mode
        host, port = self.pasv()
        if not host:
            print("[Error] Failed to enter passive mode")
            return None
        
        # Connect data socket
        data_sock = self._connect_data_socket(host, port)
        if not data_sock:
            return None
        
        # Send LIST command
        if path:
            response = self._send_command(f'LIST {path}')
        else:
            response = self._send_command('LIST')
        
        code, msg = self._parse_response(response)
        # 150: File status okay, about to open data connection
        if code != 150:
            print(f"[Error] LIST command failed with code {code}")
            data_sock.close()
            return None
        
        # Receive data
        data = b''
        try:
            while True:
                chunk = data_sock.recv(4096)
                if not chunk:
                    break
                data += chunk
        except socket.timeout:
            pass
        finally:
            data_sock.close()
        
        # Receive final response code
        response = self._receive_response()
        code, msg = self._parse_response(response)
        # 226: Closing data connection
        
        return data.decode('utf-8', errors='ignore')
    
    def retr(self, filename, local_path=None):
        # Retrieve (download) a file from the remote server.
        # Uses PASV mode to establish data connection.
        # Args:
        #     filename (str): Remote filename to retrieve
        #     local_path (str): Local path to save file (default: same as filename)
        # Returns:
        #     bool: True if successful, False otherwise
        if not local_path:
            local_path = filename
        
        # Enter passive mode
        host, port = self.pasv()
        if not host:
            print("[Error] Failed to enter passive mode")
            return False
        
        # Connect data socket
        data_sock = self._connect_data_socket(host, port)
        if not data_sock:
            return False
        
        # Send RETR command
        response = self._send_command(f'RETR {filename}')
        code, msg = self._parse_response(response)
        # 150: File status okay, about to open data connection
        if code != 150:
            print(f"[Error] RETR command failed with code {code}")
            data_sock.close()
            return False
        
        # Receive and save file
        try:
            with open(local_path, 'wb') as f:
                while True:
                    chunk = data_sock.recv(4096)
                    if not chunk:
                        break
                    f.write(chunk)
            print(f"[Success] File saved to {local_path}")
        except IOError as e:
            print(f"[Error] Failed to save file: {e}")
            data_sock.close()
            return False
        finally:
            data_sock.close()
        
        # Receive final response code
        response = self._receive_response()
        code, msg = self._parse_response(response)
        # 226: Closing data connection
        
        return True
    
    def quit(self):
        # Send QUIT command and close control connection.
        
        # Returns: bool: True if successful
        if not self.control_socket:
            return False
        
        response = self._send_command('QUIT')
        code, msg = self._parse_response(response)
        # 221: Service closing control connection
        
        try:
            self.control_socket.close()
        except:
            pass
        
        self.control_socket = None
        self.logged_in = False
        return True
    
    def close(self):
        """
        Close all connections.
        """
        if self.control_socket:
            try:
                self.control_socket.close()
            except:
                pass
        
        if self.data_socket:
            try:
                self.data_socket.close()
            except:
                pass
        
        self.control_socket = None
        self.data_socket = None
        self.logged_in = False


def main():
    # Example usage of FTP client.
    # Configuration - adjust these values
    FTP_SERVER = 'localhost'  # Change to your FTP server
    FTP_PORT = 21
    USERNAME = 'testuser'      # Change to your FTP username
    PASSWORD = 'testpass'      # Change to your FTP password
    
    # Create FTP client
    client = FTPClient(FTP_SERVER, FTP_PORT)
    
    try:
        # Connect to FTP server
        if not client.connect():
            print("[Error] Could not connect to FTP server")
            return
        
        # Authenticate
        print("\n[*] Authenticating...")
        if not client.user(USERNAME):
            print("[Error] USER command failed")
            client.close()
            return
        
        if not client.password(PASSWORD):
            print("[Error] PASS command failed")
            client.close()
            return
        
        print("[Success] Logged in successfully")
        
        # List root directory
        print("\n[*] Listing root directory...")
        listing = client.list()
        if listing:
            print(listing)
        
        # Retrieve a test file (if it exists)
        print("\n[*] Attempting to retrieve a test file...")
        # Uncomment and modify to test file retrieval
        # client.retr('test.txt', 'test_downloaded.txt')
        
        # Quit
        print("\n[*] Disconnecting...")
        client.quit()
        print("[Success] Disconnected")
        
    except KeyboardInterrupt:
        print("\n[*] Interrupted by user")
        client.close()
    except Exception as e:
        print(f"[Error] Unexpected error: {e}")
        client.close()


if __name__ == '__main__':
    main()
