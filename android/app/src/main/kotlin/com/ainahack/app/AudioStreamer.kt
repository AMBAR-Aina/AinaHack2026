package com.ainahack.app

import android.media.AudioRecord

// Streams captured playback to the live socket in messages of about 200 ms.
class AudioStreamer(
    private val audioRecord: AudioRecord,
    private val connection: LiveConnection,
) : Thread("AudioStreamer") {
    @Volatile
    private var isStreaming = true

    override fun run() {
        // ENCODING_PCM_16BIT arrives in native byte order, which is little-endian on every Android ABI.
        val chunk = ByteArray(audioRecord.sampleRate * BYTES_PER_SAMPLE / MESSAGES_PER_SECOND)
        audioRecord.startRecording()
        while (isStreaming) {
            val byteCount = audioRecord.read(chunk, 0, chunk.size)
            check(byteCount >= 0) { "AudioRecord.read failed with $byteCount" }
            if (byteCount > 0) {
                connection.send(LiveFrameKind.AUDIO, chunk.copyOf(byteCount))
            }
        }
        audioRecord.stop()
        audioRecord.release()
    }

    fun finish() {
        isStreaming = false
        join()
    }

    private companion object {
        const val BYTES_PER_SAMPLE = 2
        const val MESSAGES_PER_SECOND = 5
    }
}
