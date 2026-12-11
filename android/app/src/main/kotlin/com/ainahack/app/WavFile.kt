package com.ainahack.app

import android.util.Log
import java.io.File
import java.io.RandomAccessFile
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.abs
import kotlin.math.max

// 16-bit mono PCM; the header is rewritten on close once the data size is known.
class WavFile(val file: File, private val sampleRateHertz: Int) {
    private val output = RandomAccessFile(file, "rw").apply { write(ByteArray(HEADER_SIZE_BYTES)) }
    private var dataSizeBytes = 0
    private var peakAmplitude = 0

    val durationSeconds: Float
        get() = dataSizeBytes.toFloat() / (sampleRateHertz * BYTES_PER_SAMPLE)

    fun write(samples: ShortArray, sampleCount: Int) {
        val bytes = ByteBuffer.allocate(sampleCount * BYTES_PER_SAMPLE).order(ByteOrder.LITTLE_ENDIAN)
        for (index in 0 until sampleCount) {
            bytes.putShort(samples[index])
            peakAmplitude = max(peakAmplitude, abs(samples[index].toInt()))
        }
        output.write(bytes.array())
        dataSizeBytes += bytes.capacity()
    }

    fun close() {
        output.seek(0)
        output.write(header())
        output.close()
        // A peak of 0 means the playing app opted out of audio capture.
        Log.d(TAG, "Saved ${file.name}: ${"%.1f".format(durationSeconds)} s, peak amplitude $peakAmplitude")
    }

    private fun header(): ByteArray = ByteBuffer.allocate(HEADER_SIZE_BYTES).order(ByteOrder.LITTLE_ENDIAN)
        .put("RIFF".toByteArray())
        .putInt(HEADER_SIZE_BYTES - 8 + dataSizeBytes)
        .put("WAVEfmt ".toByteArray())
        .putInt(16)
        .putShort(1)
        .putShort(1)
        .putInt(sampleRateHertz)
        .putInt(sampleRateHertz * BYTES_PER_SAMPLE)
        .putShort(BYTES_PER_SAMPLE.toShort())
        .putShort(16)
        .put("data".toByteArray())
        .putInt(dataSizeBytes)
        .array()

    private companion object {
        const val TAG = "ReelAudio"
        const val HEADER_SIZE_BYTES = 44
        const val BYTES_PER_SAMPLE = 2
    }
}
