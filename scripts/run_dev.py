"""Start the backend, wait for it, then start Vite: python -m scripts.run_dev."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request


def responding(url, *, backend=False):
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            if response.status != 200:
                return False
            if not backend:
                return True
            return {'status', 'nvidia_nim_configured', 'supabase_configured'} <= json.load(response).keys()
    except Exception:
        return False


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend-port', type=int, default=8001)
    args = parser.parse_args(argv)
    if not 1 <= args.backend_port <= 65535:
        parser.error('--backend-port must be between 1 and 65535')
    backend_url = f'http://127.0.0.1:{args.backend_port}'
    backend_root = backend_url + '/'
    frontend_env = {**os.environ, 'CLAIMSPRO_BACKEND_URL': backend_url}
    root = Path(__file__).resolve().parents[1]
    npm = shutil.which('npm.cmd') or shutil.which('npm')
    if not npm:
        raise SystemExit('Node/npm is required to start Vite.')
    children = []
    try:
        if not responding(backend_root, backend=True):
            backend = subprocess.Popen([sys.executable,'-m','uvicorn','backend.main:app','--host','127.0.0.1','--port',str(args.backend_port)],cwd=root)
            children.append(backend)
            for _ in range(100):
                if backend.poll() is not None:
                    raise RuntimeError('Backend exited. See its startup error above.')
                if responding(backend_root, backend=True):
                    break
                time.sleep(.2)
            else:
                raise RuntimeError('Backend did not become ready; Vite was not started.')
        if not responding('http://127.0.0.1:5173/'):
            children.append(subprocess.Popen([npm,'run','dev','--','--host','127.0.0.1'],cwd=root/'frontend',env=frontend_env))
        print(f'Backend {backend_url} | Website http://127.0.0.1:5173', flush=True)
        if not children:
            print('Both services are already running.')
            return
        while all(child.poll() is None for child in children):
            time.sleep(.5)
    except KeyboardInterrupt:
        pass
    finally:
        for child in children:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()


if __name__ == '__main__':
    main()
