package com.ainahack.app

import android.annotation.SuppressLint
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.sqrt

// Records the creator reading a draft from the microphone and cuts it at pauses into in-memory WAV
// phrases, so each one can be transcribed and fact-checked while they keep talking. While a phrase
// grows, it also hands out the phrase so far, so its words can show before the pause.
// Pre: the app holds RECORD_AUDIO.
@SuppressLint("MissingPermission")
class DraftRecorder(
    private val onLevel: (Double) -> Unit,
    private val onPartialPhrase: (Int, ByteArray) -> Unit,
    private val onPhrase: (Int, ByteArray) -> Unit,
    private val onFinished: () -> Unit,
) : Thread("DraftRecorder") {
    private val audioRecord =
        AudioRecord(
            MediaRecorder.AudioSource.VOICE_RECOGNITION,
            SAMPLE_RATE_HERTZ,
            AudioFormat.CHANNEL_IN_MONO,
            AudioFormat.ENCODING_PCM_16BIT,
            AudioRecord.getMinBufferSize(SAMPLE_RATE_HERTZ, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT),
        )

    @Volatile
    private var isRecording = true

    private var phraseIndex = 0

    override fun run() {
        val samples = ShortArray(SAMPLE_RATE_HERTZ / READS_PER_SECOND)
        val phrase = ByteArrayOutputStream()
        val recentRms = ArrayDeque<Double>()
        var speechSeconds = 0f
        var trailingSilenceSeconds = 0f
        var unsharedSeconds = 0f
        audioRecord.startRecording()
        while (isRecording) {
            val sampleCount = audioRecord.read(samples, 0, samples.size)
            check(sampleCount >= 0) { "AudioRecord.read failed with $sampleCount" }
            val readSeconds = sampleCount.toFloat() / SAMPLE_RATE_HERTZ
            phrase.write(littleEndianBytes(samples, sampleCount))
            unsharedSeconds += readSeconds
            val rms = rms(samples, sampleCount)
            onLevel(rms)
            recentRms.addLast(rms)
            if (recentRms.size > NOISE_FLOOR_WINDOW_READS) recentRms.removeFirst()
            if (rms >= maxOf(SPEECH_MIN_RMS, recentRms.min() * SPEECH_TO_NOISE_RATIO)) {
                speechSeconds += readSeconds
                trailingSilenceSeconds = 0f
            } else {
                trailingSilenceSeconds += readSeconds
            }
            val isPhraseOver = speechSeconds >= MIN_PHRASE_SPEECH_SECONDS && trailingSilenceSeconds >= PAUSE_SECONDS
            if (isPhraseOver || phrase.size() >= MAX_PHRASE_BYTES) {
                finishPhrase(phrase, speechSeconds)
                speechSeconds = 0f
                trailingSilenceSeconds = 0f
                unsharedSeconds = 0f
            } else if (speechSeconds >= MIN_SPEECH_SECONDS && unsharedSeconds >= PARTIAL_PHRASE_SECONDS) {
                onPartialPhrase(phraseIndex, wav(phrase.toByteArray()))
                unsharedSeconds = 0f
            }
        }
        audioRecord.stop()
        audioRecord.release()
        finishPhrase(phrase, speechSeconds)
        onFinished()
    }

    fun finish() {
        isRecording = false
    }

    private fun finishPhrase(
        phrase: ByteArrayOutputStream,
        speechSeconds: Float,
    ) {
        if (speechSeconds >= MIN_SPEECH_SECONDS) onPhrase(phraseIndex++, wav(phrase.toByteArray()))
        phrase.reset()
    }

    private fun littleEndianBytes(
        samples: ShortArray,
        sampleCount: Int,
    ): ByteArray {
        val bytes = ByteBuffer.allocate(sampleCount * BYTES_PER_SAMPLE).order(ByteOrder.LITTLE_ENDIAN)
        for (index in 0 until sampleCount) bytes.putShort(samples[index])
        return bytes.array()
    }

    private fun rms(
        samples: ShortArray,
        sampleCount: Int,
    ): Double {
        var sumOfSquares = 0.0
        for (index in 0 until sampleCount) sumOfSquares += samples[index].toDouble() * samples[index]
        return sqrt(sumOfSquares / maxOf(sampleCount, 1))
    }

    // 16-bit mono PCM in a RIFF/WAVE container.
    private fun wav(pcm: ByteArray): ByteArray =
        ByteBuffer
            .allocate(WAV_HEADER_BYTES + pcm.size)
            .order(ByteOrder.LITTLE_ENDIAN)
            .put("RIFF".toByteArray())
            .putInt(WAV_HEADER_BYTES - 8 + pcm.size)
            .put("WAVEfmt ".toByteArray())
            .putInt(16)
            .putShort(1)
            .putShort(1)
            .putInt(SAMPLE_RATE_HERTZ)
            .putInt(SAMPLE_RATE_HERTZ * BYTES_PER_SAMPLE)
            .putShort(BYTES_PER_SAMPLE.toShort())
            .putShort(16)
            .put("data".toByteArray())
            .putInt(pcm.size)
            .put(pcm)
            .array()

    private companion object {
        // 16 kHz mono is what speech-to-text models expect.
        const val SAMPLE_RATE_HERTZ = 16_000
        const val BYTES_PER_SAMPLE = 2
        const val WAV_HEADER_BYTES = 44
        const val READS_PER_SECOND = 20

        // Speech is a read well above the room's noise floor: the quietest read of the last 3 s.
        const val SPEECH_MIN_RMS = 300.0
        const val SPEECH_TO_NOISE_RATIO = 2.5
        const val NOISE_FLOOR_WINDOW_READS = 3 * READS_PER_SECOND

        // Short phrases lose the context speech-to-text needs, so a pause only ends a phrase after 2 s of speech.
        const val MIN_PHRASE_SPEECH_SECONDS = 2f
        const val MIN_SPEECH_SECONDS = 0.3f
        const val PAUSE_SECONDS = 0.7f
        const val PARTIAL_PHRASE_SECONDS = 1.2f
        const val MAX_PHRASE_BYTES = 12 * SAMPLE_RATE_HERTZ * BYTES_PER_SAMPLE
    }
}
