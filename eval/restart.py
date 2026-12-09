"""Check journey and appointment continuity across a real API process restart."""

import argparse
import json
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import httpx

from run import Call, detail, staff_client, tool_status


@contextmanager
def api_process(port):
    url = f'http://127.0.0.1:{port}'
    command = [sys.executable, '-m', 'uvicorn', 'vocura.app:app', '--host', '127.0.0.1',
               '--port', str(port), '--no-access-log']
    with subprocess.Popen(command) as process:
        try:
            for _ in range(50):
                if process.poll() is not None:
                    raise RuntimeError('API process exited before becoming healthy')
                try:
                    if httpx.get(f'{url}/healthz', timeout=0.5).status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.1)
            else:
                raise RuntimeError('API did not become healthy')
            yield url, process.pid
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=8)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8060)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    with api_process(args.port) as (base, first_pid):
        completed = Call(base).stage('skin')
        ref = completed.say('yes').split('Reference ')[1].split('.')[0]
        completed.end()
        saved = Call(base).stage('eye')
        saved.end()

    with api_process(args.port) as (base, second_pid):
        assert first_pid != second_pid
        after = Call(base)
        assert 'verify' in after.say('Am I booked?')
        assert ref in after.verify(completed.phone, '1997-03-02')
        timeline = detail(staff_client(base, 'SUPERVISOR'), completed)
        assert timeline['appointment_updated'] and timeline['extracted_fields']['department'] == 'skin'
        assert any(row['data'].get('appointment_ref') == ref for row in timeline['timeline'])
        tool_status(timeline, 'book_appointment', 'SUCCEEDED')
        resume = Call(base)
        assert 'verify' in resume.say('resume')
        assert 'Shall we resume' in resume.verify(saved.phone, '1997-03-02')
        assert 'You chose' in resume.say('yes')
    results = [
        {'case': 'TL-02', 'mode': 'fixture HTTP + PostgreSQL, API restart', 'outcome': 'PASS',
         'observation': 'Same appointment reference and mutation audit persisted after API restart.'},
        {'case': 'TL-03', 'mode': 'fixture HTTP + PostgreSQL, API restart', 'outcome': 'PASS',
         'observation': 'Patient registered by the booking flow successfully reverified after API restart.'},
        {'case': 'C-01', 'mode': 'fixture HTTP + PostgreSQL, API restart', 'outcome': 'PASS',
         'observation': 'Fresh call required verification before offering the persisted slot confirmation.'},
    ]
    print(json.dumps(results, indent=2))
    if args.output:
        args.output.write_text(json.dumps(results, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
