package com.ainahack.app

import android.media.AudioRecord
import java.io.File

// Reads captured playback continuously and saves it in short chunks while a reel is on screen,
// so each chunk can be fact-checked while the user is still watching.
class ReelAudioRecorder(
    private val audioRecord: AudioRecord,
    private val outputDirectory: File,
    private val onChunkSaved: (File) -> Unit,
) : Thread("ReelAudioRecorder") {
    @Volatile
    private var isRecording = true

    override fun run() {
        val samples = ShortArray(audioRecord.sampleRate / READS_PER_SECOND)
        var reelChunk: WavFile? = null
        audioRecord.startRecording()
        while (isRecording) {
            val sampleCount = audioRecord.read(samples, 0, samples.size)
            check(sampleCount >= 0) { "AudioRecord.read failed with $sampleCount" }
            if (ReelState.isReelOnScreen) {
                val chunk = reelChunk ?: WavFile(File(outputDirectory, "reel-${System.currentTimeMillis()}.wav"), audioRecord.sampleRate)
                chunk.write(samples, sampleCount)
                val isChunkFull = chunk.durationSeconds >= CHUNK_DURATION_SECONDS
                if (isChunkFull) save(chunk)
                reelChunk = if (isChunkFull) null else chunk
            } else {
                reelChunk?.let(::save)
                reelChunk = null
            }
        }
        reelChunk?.let(::save)
        audioRecord.stop()
        audioRecord.release()
    }

    fun finish() {
        isRecording = false
        join()
    }

    private fun save(chunk: WavFile) {
        chunk.close()
        onChunkSaved(chunk.file)
    }

    private companion object {
        const val READS_PER_SECOND = 10
        const val CHUNK_DURATION_SECONDS = 15f
    }
}
