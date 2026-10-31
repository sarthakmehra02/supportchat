"""Start the backend, wait for it, then start Vite: python -m scripts.run_dev."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request


def responding(url):
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            return response.status == 200
    except Exception:
        return False


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    root = Path(__file__).resolve().parents[1]
    npm = shutil.which('npm.cmd') or shutil.which('npm')
    if not npm:
        raise SystemExit('Node/npm is required to start Vite.')
    children = []
    try:
        if not responding('http://127.0.0.1:8000/'):
            backend = subprocess.Popen([sys.executable,'-m','uvicorn','backend.main:app','--host','127.0.0.1','--port','8000'],cwd=root)
            children.append(backend)
            for _ in range(100):
                if backend.poll() is not None:
                    raise RuntimeError('Backend exited. See its startup error above.')
                if responding('http://127.0.0.1:8000/'):
                    break
                time.sleep(.2)
            else:
                raise RuntimeError('Backend did not become ready; Vite was not started.')
        if not responding('http://127.0.0.1:5173/'):
            children.append(subprocess.Popen([npm,'run','dev','--','--host','127.0.0.1'],cwd=root/'frontend'))
        print('Backend: http://127.0.0.1:8000 | Website: http://127.0.0.1:5173',flush=True)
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
