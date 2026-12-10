"""LiveKit room adapter. All speech content is supplied by the backend."""

import asyncio
import os
import secrets
import sys
from contextlib import suppress
from pathlib import Path

import httpx
from dotenv import load_dotenv
from livekit.agents import Agent, AgentServer, AgentSession, StopResponse, cli, room_io, stt
from livekit.plugins import silero


LANGUAGES = {'en': 'en-IN', 'hi': 'hi-IN', 'hi-en': 'hi-IN'}
if __name__ == '__main__':
    load_dotenv(Path.cwd() / '.env', override=False)

def windows_demo_load(worker):
    # The native demo supports two callers. The host CPU meter can read 100% even at idle.
    return min(len(worker.active_jobs) / 2, 1.0)


server = (AgentServer(num_idle_processes=1, load_fnc=windows_demo_load)
          if sys.platform == 'win32' else AgentServer(num_idle_processes=1))


class Reception(Agent):
    def __init__(self, http, call_id, language, speech, recognizer):
        super().__init__(instructions='Speak only utterances returned by the Vocura backend.')
        self.http = http
        self.call_id = call_id
        self.language = language
        self.speech = speech
        self.recognizer = recognizer
        self.generation = 0
        self.turn_id = secrets.token_hex(12)
        self.confidence = 0.0
        self.handoff = None
        self.urgent_partial = False
        self.speech_started = False
        self.poller = None
        self.check_timer = None
        self.last_completed = -1.0

    async def on_enter(self):
        line = 'I’m Vocura, your AI receptionist. How can I help?' if self.language == 'en' else (
            'मैं वोकरा, एआई रिसेप्शनिस्ट हूँ। मैं कैसे मदद करूँ?')
        self.session.say(line, allow_interruptions=True, add_to_chat_ctx=False)
        self.poller = asyncio.create_task(self.watch_status())

    async def check_communication(self, kind):
        try:
            response = await self.http.post(f'/internal/calls/{self.call_id}/communication/{kind}')
            response.raise_for_status()
            result = response.json()
            if result['utterances'] and not result['handoff_status']:
                self.speak(result)
        except httpx.HTTPError:
            pass

    def clear_timer(self):
        if self.check_timer:
            self.check_timer.cancel()
            self.check_timer = None

    def user_state(self, event):
        if event.new_state == 'speaking':
            self.clear_timer()
            self.last_completed = -1.0
        elif event.old_state == 'speaking' and self.last_completed < 0 and not self.handoff:
            self.schedule_check('speech.unusable')

    def schedule_check(self, kind):
        self.clear_timer()
        loop = asyncio.get_running_loop()
        deadline = loop.time() + 20

        def check():
            if kind == 'speech.unusable' and getattr(self.recognizer, 'decoding', False) and loop.time() < deadline:
                self.check_timer = loop.call_later(1, check)
                return
            asyncio.create_task(self.check_communication(kind))

        self.check_timer = loop.call_later(4, check)

    async def on_exit(self):
        self.clear_timer()
        if self.poller:
            self.poller.cancel()
            with suppress(asyncio.CancelledError):
                await self.poller

    async def submit(self, text, final, confidence):
        response = await self.http.post('/internal/turns', json={
            'call_id': self.call_id, 'turn_id': self.turn_id, 'text': text,
            'language': self.language, 'confidence': confidence, 'final': final, 'source': 'voice',
        })
        response.raise_for_status()
        return response.json()

    async def stt_node(self, audio, model_settings):
        async for event in Agent.default.stt_node(self, audio, model_settings):
            if event.type == stt.SpeechEventType.START_OF_SPEECH:
                self.speech_started = True
                self.generation += 1
                self.turn_id = secrets.token_hex(12)
                self.urgent_partial = False
                self.confidence = 0.0
            elif event.alternatives:
                data = event.alternatives[0]
                if event.type == stt.SpeechEventType.FINAL_TRANSCRIPT:
                    if data.text.strip():
                        self.clear_timer()
                    self.confidence = data.confidence
                    detected = str(data.language).split('-')[0].lower()
                    if detected in ('en', 'hi') and self.language != 'hi-en':
                        self.language = detected
                elif event.type == stt.SpeechEventType.INTERIM_TRANSCRIPT and not self.urgent_partial and self.handoff != 'CONNECTED':
                    try:
                        partial = await self.submit(data.text, False, data.confidence)
                        if partial['interruption']:
                            self.urgent_partial = True
                            self.session.interrupt(force=True)
                    except httpx.HTTPError:
                        pass
            yield event

    def speak(self, outcome):
        if outcome['interruption']:
            self.session.interrupt(force=True)
        self.handoff = outcome['handoff_status']
        if self.handoff == 'CONNECTED':
            self.clear_timer()
            return
        if not outcome['utterances']:
            return
        utterance = outcome['utterances'][0]
        self.speech.update_options(target_language_code=LANGUAGES[utterance['lang']])
        self.session.say(' '.join(item['text'] for item in outcome['utterances']),
                         allow_interruptions=True, add_to_chat_ctx=False)

    async def on_user_turn_completed(self, turn_ctx, new_message):
        if self.handoff == "CONNECTED":
            raise StopResponse
        text = new_message.text_content
        if not text and not self.speech_started:
            raise StopResponse
        self.speech_started = False
        self.last_completed = asyncio.get_running_loop().time()
        self.clear_timer()
        generation = self.generation
        try:
            outcome = await self.submit(text or '', True, self.confidence)
            if generation == self.generation and (not self.handoff or self.handoff != outcome['handoff_status']):
                self.speak(outcome)
        except httpx.HTTPError:
            self.session.interrupt(force=True)
        raise StopResponse

    async def watch_status(self):
        while True:
            await asyncio.sleep(0.6)
            try:
                response = await self.http.get(f'/internal/calls/{self.call_id}/status')
                response.raise_for_status()
                status = response.json()
            except httpx.HTTPError:
                continue
            if status['state'] == 'S19':
                self.session.interrupt(force=True)
                return
            if status['handoff_status'] and status['handoff_status'] != self.handoff:
                self.generation += 1
                self.speak(status)


def transcription_provider():
    provider = os.getenv('VOCURA_STT_PROVIDER', 'local')
    if provider not in ('local', 'sarvam'):
        raise ValueError('VOCURA_STT_PROVIDER must be local or sarvam')
    if provider == 'sarvam' and not os.getenv('SARVAM_API_KEY'):
        raise ValueError('Set SARVAM_API_KEY in the worker environment to use live Sarvam transcription.')
    return provider


async def speech_providers(language):
    provider = transcription_provider()
    if provider == 'local':
        from local_speech import LocalRecognizer
        recognizer = await asyncio.to_thread(LocalRecognizer)
    else:
        from livekit.plugins import sarvam
        recognizer = sarvam.STTRealtime(language='auto', model='saaras:v4',
                                        mode='codemix' if language == 'hi-en' else 'transcribe')
    from local_speech import LocalSpeech
    speech = await asyncio.to_thread(LocalSpeech, LANGUAGES[language])
    return recognizer, speech


@server.rtc_session(agent_name='vocura')
async def reception(ctx):
    language = ctx.job.metadata or 'en'
    if language not in LANGUAGES:
        language = 'en'
    token = os.getenv('VOCURA_SERVICE_TOKEN')
    if not token:
        raise RuntimeError('VOCURA_SERVICE_TOKEN is required')
    http = httpx.AsyncClient(base_url=os.getenv('VOCURA_API_URL', 'http://127.0.0.1:8000'),
                             headers={'Authorization': f'Bearer {token}'}, timeout=2.0)
    ctx.add_shutdown_callback(http.aclose)
    call_id = ctx.job.room.name
    await ctx.connect()
    recognizer, speech = await speech_providers(language)
    session = AgentSession(
        stt=recognizer,
        tts=speech,
        vad=silero.VAD.load(),
    )
    agent = Reception(http, call_id, language, speech, recognizer)
    session.on('user_state_changed', agent.user_state)

    def track_lost(publication, participant):
        if participant.identity == f'caller-{call_id}':
            agent.schedule_check('mic.lost')

    ctx.room.on('track_unpublished', track_lost)
    await session.start(
        room=ctx.room,
        agent=agent,
        room_options=room_io.RoomOptions(participant_identity=f'caller-{call_id}', text_input=False),
        record=False,
    )


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] in ('start', 'dev'):
        try:
            transcription_provider()
        except ValueError as error:
            raise SystemExit(str(error)) from error
    cli.run_app(server)
