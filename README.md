# File Transfer Protocols

This project contains simple Python implementations of FTP and TFTP.

## What is this?

It is a small learning project that shows how file transfer protocols work using Python sockets. It includes:

- an FTP client for connecting to FTP servers and downloading files
- a TFTP client and server for simple file upload and download over UDP
- enhanced TFTP versions with error handling and retransmission

## Quick Start

### FTP

```python
from ftp_client import FTPClient

client = FTPClient('ftp.example.com', 21)
client.connect()
client.user('username')
client.password('password')
print(client.list())
client.retr('remote_file.txt', 'local_file.txt')
client.quit()
```

### TFTP

Start the server:

```bash
python tftp_server.py
```

Download a file:

```bash
python tftp_client.py read localhost test.txt
```

Upload a file:

```bash
python tftp_client.py write localhost myfile.txt
```

## Notes

- `tftp_files/` is used as the server storage folder.
- The enhanced TFTP files are for testing block checks, retries, and packet capture.
