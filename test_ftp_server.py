# Simple Test FTP Server using pyftpdlib

# This script creates a quick test FTP server for testing the FTP client.

# Requirements:
#     pip install pyftpdlib

# Usage:
#     python test_ftp_server.py

# The server will:
# - Run on localhost:2121
# - Serve files from ./ftp_test_data/ directory
# - Accept user: testuser / password: testpass

import os
import sys

try:
    from pyftpdlib.authorizers import DummyAuthorizer
    from pyftpdlib.handlers import FTPHandler
    from pyftpdlib.servers import FTPServer
except ImportError:
    print("Error: pyftpdlib not installed")
    print("Install it with: pip install pyftpdlib")
    sys.exit(1)


def setup_test_directory():
    # Create test directory and test files.
    ftp_dir = os.path.join(os.path.dirname(__file__), 'ftp_test_data')
    os.makedirs(ftp_dir, exist_ok=True)
    
    # Create test files
    test_files = {
        'test.txt': 'This is a test file for FTP download.\nYou can modify this content.\n',
        'readme.txt': 'Welcome to the test FTP server!\nFeel free to download or upload files.\n',
        'data.txt': 'Sample data file\n' * 100,  # Larger file
    }
    
    for filename, content in test_files.items():
        filepath = os.path.join(ftp_dir, filename)
        if not os.path.exists(filepath):
            with open(filepath, 'w') as f:
                f.write(content)
            print(f"[*] Created test file: {filepath}")
    
    return ftp_dir


def main():
    # Start the test FTP server.
    print("\n" + "=" * 60)
    print("Simple Test FTP Server")
    print("=" * 60)
    
    # Set up test directory
    ftp_dir = setup_test_directory()
    
    # Set up authorizer
    authorizer = DummyAuthorizer()
    
    # Add test users
    # Syntax: add_user(username, password, homedir, perm)
    authorizer.add_user(
        username='testuser',
        password='testpass',
        homedir=ftp_dir,
        perm='elradfmw'  # elis(list), radfmw(read/write/delete/append/create/chmod)
    )
    
    # Optional: Add anonymous user
    # Uncomment to enable anonymous login
    # authorizer.add_anonymous(homedir=ftp_dir, perm='elr')
    
    # Set up FTP handler
    handler = FTPHandler
    handler.authorizer = authorizer
    handler.banner = "Test FTP Server Ready"
    
    # Optionally set permissive settings for testing
    handler.permit_foreign_addresses = True
    
    # Create server
    server_address = ('127.0.0.1', 2121)
    server = FTPServer(server_address, handler)
    
    print(f"\n[*] FTP Server Configuration:")
    print(f"    Host: 127.0.0.1")
    print(f"    Port: 2121")
    print(f"    Serve directory: {ftp_dir}")
    print(f"\n[*] Test User:")
    print(f"    Username: testuser")
    print(f"    Password: testpass")
    print(f"\n[*] Connection Details for FTP Client:")
    print(f"    FTPClient('localhost', 2121)")
    print(f"    client.user('testuser')")
    print(f"    client.password('testpass')")
    
    print(f"\n{'='*60}")
    print("Server starting... Press Ctrl+C to stop")
    print("=" * 60 + "\n")
    
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[*] Shutting down FTP server...")
        server.close_all()
        print("[*] FTP server stopped")


if __name__ == '__main__':
    main()
