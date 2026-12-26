package app.bawk.voice.core

import kotlin.math.abs
import kotlin.math.floor

/** Raw 16 kHz mono sound: conversion, level, and cutting long speech at pauses. */
object Sound {
    const val RATE = 16_000

    // Speech is cut for early recognition once this much is waiting.
    const val CHUNK_SECONDS = 24
    // The cut goes at the quietest moment in this last stretch of the chunk.
    private const val SEARCH_SECONDS = 12
    private const val WINDOW = RATE * 3 / 10
    private const val STEP = RATE / 50

    // Below this peak the microphone delivered nothing usable.
    private const val SILENT_PEAK = 0.0015f
    private const val SHORTEST = RATE / 5
    private const val GOOD_LEVEL = 0.35
    private const val MOST_GAIN = 30.0

    fun fromPcm16(data: ByteArray, size: Int = data.size): FloatArray = FloatArray(size / 2) { i ->
        ((data[i * 2 + 1].toInt() shl 8) or (data[i * 2].toInt() and 0xff)) / 32768f
    }

    fun isEmpty(samples: FloatArray): Boolean = samples.size < SHORTEST || samples.none { abs(it) >= SILENT_PEAK }

    /** Raises quiet speech, such as a whisper, to a normal level. Never lowers it. */
    fun evenLevel(samples: FloatArray): FloatArray {
        val sorted = FloatArray(samples.size) { abs(samples[it]) }.apply { sort() }
        if (sorted.isEmpty()) return samples
        val at = (sorted.size - 1) * 0.995
        val low = floor(at).toInt()
        val high = minOf(low + 1, sorted.size - 1)
        val loud = sorted[low] + (sorted[high] - sorted[low]) * (at - low)
        val gain = if (loud <= 0) 1.0 else (GOOD_LEVEL / loud).coerceIn(1.0, MOST_GAIN)
        return if (gain == 1.0) samples else FloatArray(samples.size) { (samples[it] * gain).toFloat().coerceIn(-1f, 1f) }
    }

    /** Index of the middle of the quietest 0.3 s in the last part of the samples. */
    fun quietestCut(samples: FloatArray): Int {
        val start = maxOf(0, samples.size - SEARCH_SECONDS * RATE)
        val length = samples.size - start
        if (length <= WINDOW) return samples.size
        val total = DoubleArray(length + 1)
        for (i in 0 until length) total[i + 1] = total[i] + samples[start + i].toDouble() * samples[start + i]
        val quietest = (0 until length - WINDOW step STEP).minBy { total[it + WINDOW] - total[it] }
        return start + quietest + WINDOW / 2
    }
}

/** One dictation: hands each long part over for recognition while the person still talks. */
class SpeechParts(private val onPart: (FloatArray) -> Unit) {
    private var waiting = ByteArray(PART + RESERVE)
    private var size = 0

    fun add(data: ByteArray, length: Int = data.size) {
        if (size + length > waiting.size) waiting = waiting.copyOf(maxOf(waiting.size * 2, size + length))
        data.copyInto(waiting, size, 0, length)
        size += length
        while (size >= PART) {
            val window = Sound.fromPcm16(waiting, PART)
            val cut = Sound.quietestCut(window)
            onPart(window.copyOf(cut))
            waiting.copyInto(waiting, 0, cut * 2, size)
            size -= cut * 2
        }
    }

    fun finish() {
        if (size > 0) onPart(Sound.fromPcm16(waiting, size))
        size = 0
    }

    private companion object {
        const val PART = Sound.CHUNK_SECONDS * Sound.RATE * 2
        const val RESERVE = Sound.RATE * 2
    }
}
