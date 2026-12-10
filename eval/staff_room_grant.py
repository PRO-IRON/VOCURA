import os
import secrets
import socket
import subprocess
import sys
import time

import httpx
import jwt


def main():
    env = os.environ.copy()
    env.update(VOCURA_MODE='live', VOCURA_SYNTHETIC_STAFF_IN_LIVE='1',
               LIVEKIT_URL='ws://127.0.0.1:1', LIVEKIT_PUBLIC_URL='ws://127.0.0.1:1',
               LIVEKIT_API_KEY=secrets.token_hex(16), LIVEKIT_API_SECRET=secrets.token_hex(32))
    for key in ('VOCURA_FIXTURE_NURSE_TOKEN', 'VOCURA_FIXTURE_FRONT_DESK_TOKEN'):
        env[key] = secrets.token_hex(32)
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    process = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'vocura.app:app', '--host',
                                '127.0.0.1', '--port', str(port), '--no-access-log'], env=env)
    try:
        base = f'http://127.0.0.1:{port}'
        with httpx.Client(base_url=base) as patient, httpx.Client(base_url=base) as nurse, httpx.Client(base_url=base) as desk:
            for _ in range(50):
                try:
                    patient.get('/healthz').raise_for_status()
                    break
                except httpx.HTTPError:
                    time.sleep(.2)
            call = patient.post('/api/calls', json={}).raise_for_status().json()['call_id']
            path = f'/api/calls/{call}'
            patient.post(path + '/handoff').raise_for_status()
            for client, role in [(nurse, 'NURSE'), (desk, 'FRONT_DESK')]:
                client.post('/api/staff/session', json={'token': env[f'VOCURA_FIXTURE_{role}_TOKEN']}).raise_for_status()
            detail = nurse.get(f'/api/staff/calls/{call}').raise_for_status().json()
            escalation = detail['handoff']['id']
            route = f'/api/staff/escalations/{escalation}'
            assert nurse.post(route + '/room-grant').status_code == 409
            nurse.post(route + '/ack').raise_for_status()
            assert desk.post(route + '/room-grant').status_code == 403
            assert patient.post(route + '/room-grant').status_code == 401
            response = nurse.post(route + '/room-grant').raise_for_status()
            token = jwt.decode(response.json()['room_token'], env['LIVEKIT_API_SECRET'], algorithms=['HS256'],
                               issuer=env['LIVEKIT_API_KEY'])
            assert response.headers['cache-control'] == 'no-store'
            assert response.json()['call_id'] == token['video']['room'] == call
            assert token['sub'] == f"staff-{response.json()['attempt']}" and token['video']['canPublishSources'] == ['microphone']
            assert token['video']['canPublishData'] is False and token['exp'] - int(time.time()) <= 60
            assert patient.get(path).json()['handoff_status'] == 'ACKNOWLEDGED'
            patient.post(path + '/end').raise_for_status()
            assert nurse.post(route + '/room-grant').status_code == 409
            print('PASS staff audio grant, authorization, room binding, expiry and closure.')
    finally:
        process.terminate()
        process.wait(timeout=10)


if __name__ == '__main__':
    main()
