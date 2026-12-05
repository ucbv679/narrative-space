#!/usr/bin/env python3
"""Open the local application; reuse only an instance from this app directory."""
import hashlib
import argparse
import json
import signal
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
WORKSPACE_ID = hashlib.sha256(str(APP_DIR).encode()).hexdigest()[:16]


def is_this_app(port):
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f'http://127.0.0.1:{port}/api/bootstrap', timeout=1) as response:
            data=json.load(response)
            return data.get('workspace_id')==WORKSPACE_ID
    except Exception:
        return False


def main():
    parser=argparse.ArgumentParser(description='Launch Frame Index')
    parser.add_argument('--background',action='store_true',help='Run without an attached terminal; stop from the app footer.')
    parser.add_argument('--no-browser',action='store_true',help='Print the address without opening the browser.')
    args=parser.parse_args()
    for port in range(8765,8776):
        if is_this_app(port):
            url=f'http://127.0.0.1:{port}/'
            print('Frame Index is already running. Opening',url)
            if not args.no_browser:webbrowser.open(url)
            return
    port=None
    for candidate in range(8765,8776):
        try:
            with socket.socket() as sock:
                # Match HTTPServer's address reuse so a recent shutdown does not
                # move the app to a different port solely due to TIME_WAIT.
                sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
                sock.bind(('127.0.0.1',candidate))
            port=candidate;break
        except OSError:
            continue
    if port is None:
        raise SystemExit('No free local port between 8765 and 8775. Close an earlier app instance and try again.')
    command=[sys.executable,str(APP_DIR/'server.py'),'--port',str(port)]
    if args.background:
        (APP_DIR/'data').mkdir(exist_ok=True)
        with (APP_DIR/'data/server.log').open('a') as log:
            child=subprocess.Popen(command,cwd=APP_DIR,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        (APP_DIR/'data/server.pid').write_text(str(child.pid))
    else:
        child=subprocess.Popen(command,cwd=APP_DIR)
    url=f'http://127.0.0.1:{port}/'
    print('\nFRAME INDEX — LOCAL YOLO LIBRARY\n')
    print('Starting',url)
    print('Stop the server from the app footer.' if args.background else 'Keep this Terminal window open while using the app. Press Control+C to stop.\n',flush=True)
    try:
        for _ in range(100):
            if child.poll() is not None:
                raise SystemExit('The server did not start. Check the message above.')
            if is_this_app(port):
                if not args.no_browser:webbrowser.open(url)
                break
            time.sleep(.15)
        else:
            print('Still starting. Open this address when ready:',url,flush=True)
        if args.background:
            print('Ready:',url,flush=True)
            return
        child.wait()
    except KeyboardInterrupt:
        if child.poll() is None:
            child.send_signal(signal.SIGINT)
            try:child.wait(timeout=5)
            except subprocess.TimeoutExpired:child.terminate();child.wait()
        print('\nFrame Index stopped. Your database is saved.')


if __name__=='__main__':
    main()
