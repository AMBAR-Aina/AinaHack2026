import numpy as np

SAMPLE_RATE_HZ = 16000
FRAME_SAMPLES = 2048
HOP_SAMPLES = 256
FRAMES_PER_SECOND = SAMPLE_RATE_HZ / HOP_SAMPLES
BAND_COUNT = 33
LOWEST_BAND_HZ = 300.0
HIGHEST_BAND_HZ = 3000.0
BITS_PER_FRAME = BAND_COUNT - 1


def fingerprint_pcm16(pcm_bytes: bytes) -> tuple[int, ...]:
    """One 32-bit word per 16 ms of 16 kHz mono PCM: the sign of each band-energy difference
    between neighbouring bands, compared with the previous frame."""
    samples = np.frombuffer(pcm_bytes[: len(pcm_bytes) // 2 * 2], dtype="<i2").astype(np.float64)
    if samples.size >= FRAME_SAMPLES + HOP_SAMPLES:
        frames = np.lib.stride_tricks.sliding_window_view(samples, FRAME_SAMPLES)[::HOP_SAMPLES]
        power = np.abs(np.fft.rfft(frames * np.hanning(FRAME_SAMPLES), axis=1)) ** 2
        frequencies = np.fft.rfftfreq(FRAME_SAMPLES, 1 / SAMPLE_RATE_HZ)
        band_edges = np.geomspace(LOWEST_BAND_HZ, HIGHEST_BAND_HZ, BAND_COUNT + 1)
        band_of_bin = np.digitize(frequencies, band_edges) - 1
        band_energy = np.stack(
            [power[:, band_of_bin == band].sum(axis=1) for band in range(BAND_COUNT)],
            axis=1,
        )
        across_bands = band_energy[:, :-1] - band_energy[:, 1:]
        bits = (across_bands[1:] - across_bands[:-1]) > 0
        bit_values = np.left_shift(np.uint64(1), np.arange(BITS_PER_FRAME, dtype=np.uint64))
        words = (bits.astype(np.uint64) * bit_values).sum(axis=1)
        return tuple(int(word) for word in words)
    return ()


def lowest_bit_error_rate(
    query: tuple[int, ...],
    reference: tuple[int, ...],
    *,
    min_overlap_frames: int,
) -> float:
    """Pre: min_overlap_frames >= 1. Post: the fraction of differing bits at the best alignment
    of query against reference with at least min_overlap_frames in common, or 1.0 if none."""
    query_words = np.array(query, dtype=np.uint32)
    reference_words = np.array(reference, dtype=np.uint32)
    lowest = 1.0
    for offset in range(
        -(len(query) - min_overlap_frames), len(reference) - min_overlap_frames + 1
    ):
        query_start = max(0, -offset)
        reference_start = max(0, offset)
        overlap = min(len(query) - query_start, len(reference) - reference_start)
        differing_bits = int(
            np.bitwise_count(
                query_words[query_start : query_start + overlap]
                ^ reference_words[reference_start : reference_start + overlap]
            ).sum()
        )
        lowest = min(lowest, differing_bits / (BITS_PER_FRAME * overlap))
    return lowest
