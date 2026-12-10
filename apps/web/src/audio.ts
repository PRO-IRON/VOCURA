import type { RemoteTrack } from 'livekit-client'

// Count inbound audio RTP packets on this subscribed peer track while its audio element is playing.
export async function incomingAudio(track: Pick<RemoteTrack, 'getRTCStatsReport' | 'isMuted' | 'mediaStreamTrack'>, player: HTMLMediaElement) {
  if (player.paused || player.muted || player.volume === 0 || track.isMuted || !track.mediaStreamTrack.enabled) return 0
  const report = await track.getRTCStatsReport()
  let packets = 0
  report?.forEach(row => {
    if (row.type === 'inbound-rtp' && (row.kind === 'audio' || row.mediaType === 'audio')) packets += row.packetsReceived ?? 0
  })
  return packets
}

export const pause = (ms: number) => new Promise<void>(resolve => window.setTimeout(resolve, ms))
