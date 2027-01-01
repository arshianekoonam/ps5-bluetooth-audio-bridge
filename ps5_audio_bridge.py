"""
PS5 Bluetooth Audio Bridge (Windows WASAPI Low-Latency Edition)

Routes live stereo audio from a PS5 DualSense controller (3.5mm AUX -> PC Line-In)
directly to any Bluetooth headphones or earbuds via dual Windows WASAPI streams,
bypassing the slow Windows "Listen to this device" mixer and applying a continuous
2-pole IIR De-Hiss filter to remove analog cable hiss without noise-gate pumping.
"""

from __future__ import annotations

import argparse
import array
import sys
import threading
import time
from typing import Any

import sounddevice as sd

__version__ = "1.0.0"

DEFAULT_ALPHA = 0.52
DEFAULT_BLOCKSIZE = 512
DEFAULT_PREBUFFER_MS = 40


class DeHissFilter:
    """Continuous 2-pole cascaded IIR low-pass filter for high-frequency analog hiss.

    Unlike noise gates or expanders, this filter never chops or pumps audio volume
    between quiet and loud scenes, preventing rhythmic artifacts while smoothing out
    high-frequency sizzle from analog AUX cables and sound cards.
    """

    def __init__(self, alpha: float = DEFAULT_ALPHA) -> None:
        if not (0.0 < alpha <= 1.0):
            raise ValueError("alpha must be within (0.0, 1.0]")
        self.alpha = alpha
        self.yl1 = 0.0
        self.yl2 = 0.0
        self.yr1 = 0.0
        self.yr2 = 0.0

    def process(self, raw_bytes: bytes) -> bytes:
        """Filter an interleaved 16-bit PCM stereo buffer in place and return bytes."""
        arr = array.array("h")
        arr.frombytes(raw_bytes)
        limit = len(arr) - (len(arr) % 2)
        if limit == 0:
            return raw_bytes

        a = self.alpha
        yl1, yl2, yr1, yr2 = self.yl1, self.yl2, self.yr1, self.yr2
        for i in range(0, limit, 2):
            yl1 += a * (arr[i] - yl1)
            yl2 += a * (yl1 - yl2)
            yr1 += a * (arr[i + 1] - yr1)
            yr2 += a * (yr1 - yr2)
            arr[i] = int(yl2)
            arr[i + 1] = int(yr2)

        self.yl1, self.yl2, self.yr1, self.yr2 = yl1, yl2, yr1, yr2
        return arr.tobytes()


class AudioResampler:
    """Zero-dependency stateful linear sample-rate converter for 16-bit stereo PCM.

    Maintains phase and boundary sample continuity across audio blocks so Python 3.13+
    (where stdlib ``audioop`` was removed) runs seamlessly without extra dependencies
    or block-boundary clicks when input and output sample rates differ.
    """

    def __init__(self, in_rate: int, out_rate: int) -> None:
        if in_rate <= 0 or out_rate <= 0:
            raise ValueError("Sample rates must be positive integers")
        self.in_rate = in_rate
        self.out_rate = out_rate
        self.ratio = in_rate / out_rate
        self.pos = 0.0
        self.has_prev = False
        self.prev_l = 0
        self.prev_r = 0

    def process(self, raw_bytes: bytes) -> bytes:
        """Resample an interleaved 16-bit PCM stereo buffer from in_rate to out_rate."""
        if self.in_rate == self.out_rate:
            return raw_bytes

        arr = array.array("h")
        arr.frombytes(raw_bytes)
        n_in = len(arr) // 2
        if n_in == 0:
            return raw_bytes

        out = array.array("h")
        pos = self.pos
        ratio = self.ratio

        while pos < n_in - 1:
            if pos < 0.0:
                l0 = self.prev_l if self.has_prev else arr[0]
                r0 = self.prev_r if self.has_prev else arr[1]
                l1, r1 = arr[0], arr[1]
                frac = pos + 1.0
            else:
                idx = int(pos)
                frac = pos - idx
                i2 = idx * 2
                l0, r0 = arr[i2], arr[i2 + 1]
                l1, r1 = arr[i2 + 2], arr[i2 + 3]

            out.append(int(l0 + frac * (l1 - l0)))
            out.append(int(r0 + frac * (r1 - r0)))
            pos += ratio

        self.prev_l = arr[n_in * 2 - 2]
        self.prev_r = arr[n_in * 2 - 1]
        self.has_prev = True
        self.pos = pos - n_in
        return out.tobytes()


class BoundedAudioBuffer:
    """Thread-safe FIFO byte buffer capped at max_bytes to prevent latency drift."""

    def __init__(self, max_bytes: int) -> None:
        if max_bytes <= 0:
            raise ValueError("max_bytes must be positive")
        self.max_bytes = max_bytes
        self._lock = threading.Lock()
        self._buf = bytearray()

    def write(self, data: bytes) -> None:
        """Append bytes to FIFO, trimming the oldest samples if above max_bytes."""
        with self._lock:
            self._buf.extend(data)
            overflow = len(self._buf) - self.max_bytes
            if overflow > 0:
                # Keep 4-byte alignment (2 channels * 2 bytes per sample)
                trim = overflow - (overflow % 4)
                if trim < overflow:
                    trim += 4
                del self._buf[: min(trim, len(self._buf))]

    def read(self, needed: int) -> bytes:
        """Pop exact number of bytes requested, zero-padding on underrun."""
        with self._lock:
            avail = len(self._buf)
            if avail >= needed:
                chunk = bytes(self._buf[:needed])
                del self._buf[:needed]
                return chunk
            if avail > 0:
                chunk = bytes(self._buf) + (b"\x00" * (needed - avail))
                self._buf.clear()
                return chunk
            return b"\x00" * needed

    def __len__(self) -> int:
        with self._lock:
            return len(self._buf)


def mono_to_stereo(raw_bytes: bytes) -> bytes:
    """Duplicate 16-bit mono PCM samples into interleaved stereo."""
    arr = array.array("h")
    arr.frombytes(raw_bytes)
    out = array.array("h")
    for sample in arr:
        out.append(sample)
        out.append(sample)
    return out.tobytes()


def find_wasapi_hostapi(hostapis: Any) -> int | None:
    """Return the PortAudio host API index for Windows WASAPI, or None."""
    for idx, api in enumerate(hostapis):
        if "wasapi" in api["name"].lower():
            return idx
    return None


def list_wasapi_devices(devices: Any, wasapi_idx: int) -> tuple[list[tuple[int, dict[str, Any]]], list[tuple[int, dict[str, Any]]]]:
    """Collect WASAPI input devices and output devices as (index, info) tuples."""
    inputs: list[tuple[int, dict[str, Any]]] = []
    outputs: list[tuple[int, dict[str, Any]]] = []
    for idx, dev in enumerate(devices):
        if dev["hostapi"] != wasapi_idx:
            continue
        if dev["max_input_channels"] > 0:
            inputs.append((idx, dev))
        if dev["max_output_channels"] > 0:
            outputs.append((idx, dev))
    return inputs, outputs


def score_input_device(name: str) -> int:
    """Rank WASAPI input devices for AUX/Line-In capture likelihood."""
    low = name.lower()
    score = 0
    if "line in" in low or "line-in" in low:
        score += 100
    if any(k in low for k in ("aux", "jack mic", "front mic", "external")):
        score += 60
    if "realtek" in low:
        score += 10
    if "microphone array" in low:
        score -= 40
    if "stereo mix" in low:
        score -= 60
    if "hands-free" in low or "ag audio" in low:
        score -= 100
    return score


def score_output_device(name: str) -> int:
    """Rank WASAPI output devices for wireless Bluetooth stereo playback."""
    low = name.lower()
    if "hands-free" in low or "ag audio" in low:
        return -500

    score = 0
    if "stereo" in low:
        score += 80
    if any(k in low for k in ("airpods", "buds", "soundcore", "sony", "bose", "jbl", "beats", "qcy", "anker")):
        score += 60
    if "headphones" in low and "speakers" not in low:
        score += 50
    if "bluetooth" in low or "headset" in low:
        score += 20
    if any(k in low for k in ("speakers", "realtek", "projection", "display audio", "nvidia", "amd high definition", "hdmi")):
        score -= 80
    return score


def recommend_devices(
    inputs: list[tuple[int, dict[str, Any]]],
    outputs: list[tuple[int, dict[str, Any]]],
) -> tuple[int | None, int | None]:
    """Select the highest-scoring WASAPI input and output device indices."""
    best_in = max(inputs, key=lambda item: score_input_device(item[1]["name"]))[0] if inputs else None
    stereo_outputs = [item for item in outputs if "hands-free" not in item[1]["name"].lower() and "ag audio" not in item[1]["name"].lower()]
    pool = stereo_outputs if stereo_outputs else outputs
    best_out = max(pool, key=lambda item: score_output_device(item[1]["name"]))[0] if pool else None
    return best_in, best_out


def resolve_device_arg(
    query: str,
    candidates: list[tuple[int, dict[str, Any]]],
    scorer: Any = None,
) -> int:
    """Resolve a CLI device query (WASAPI ID or case-insensitive substring) to an index."""
    candidate_ids = {cid for cid, _ in candidates}
    if query.isdigit():
        idx = int(query)
        if idx in candidate_ids:
            return idx
        raise ValueError(f"WASAPI device ID {idx} not found for this direction. Run with --list to see valid IDs.")

    low = query.lower()
    matches = [(cid, dev) for cid, dev in candidates if low in dev["name"].lower()]
    if not matches:
        raise ValueError(f"No WASAPI device matching '{query}' was found. Run with --list to see valid devices.")
    if scorer is not None:
        return max(matches, key=lambda item: scorer(item[1]["name"]))[0]
    return matches[0][0]


def print_wasapi_devices(
    inputs: list[tuple[int, dict[str, Any]]],
    outputs: list[tuple[int, dict[str, Any]]],
    rec_in: int | None,
    rec_out: int | None,
) -> None:
    """Print formatted tables of available Windows WASAPI input and output endpoints."""
    print("\n--- Windows WASAPI Inputs (AUX / Line-In) ---")
    for idx, dev in inputs:
        tag = " [Recommended]" if idx == rec_in else ""
        sr = int(dev.get("default_samplerate", 0))
        print(f"  [{idx:>2}] {dev['name']} ({dev['max_input_channels']}ch, {sr}Hz){tag}")

    print("\n--- Windows WASAPI Outputs (Bluetooth Headphones / Earbuds) ---")
    for idx, dev in outputs:
        low = dev["name"].lower()
        if "hands-free" in low or "ag audio" in low:
            tag = " [Avoid: Low-quality telephony mode]"
        elif idx == rec_out:
            tag = " [Recommended]"
        else:
            tag = ""
        sr = int(dev.get("default_samplerate", 0))
        print(f"  [{idx:>2}] {dev['name']} ({dev['max_output_channels']}ch, {sr}Hz){tag}")


def prompt_device_selection(
    label: str,
    candidates: list[tuple[int, dict[str, Any]]],
    default_idx: int | None,
) -> int:
    """Prompt the user to confirm the recommended WASAPI ID or enter another."""
    valid_ids = {cid for cid, _ in candidates}
    while True:
        default_str = f" [Press Enter for {default_idx}]" if default_idx is not None else ""
        raw = input(f"\nSelect {label} ID{default_str}: ").strip()
        if not raw and default_idx is not None:
            return default_idx
        if raw.isdigit() and int(raw) in valid_ids:
            return int(raw)
        print(f"Invalid ID. Please enter one of: {sorted(valid_ids)}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line options for PS5 Bluetooth Audio Bridge."""
    parser = argparse.ArgumentParser(
        description="Low-latency Windows WASAPI PS5 AUX-to-Bluetooth audio bridge with 2-pole De-Hiss filtering."
    )
    parser.add_argument("-l", "--list", action="store_true", help="List available Windows WASAPI devices and exit.")
    parser.add_argument("-i", "--input", type=str, help="Input device ID or name substring (e.g. 'Line In').")
    parser.add_argument("-o", "--output", type=str, help="Output device ID or name substring (e.g. 'AirPods' or 'Stereo').")
    parser.add_argument("-y", "--auto", action="store_true", help="Automatically start with recommended WASAPI devices without prompting.")
    parser.add_argument(
        "--alpha",
        type=float,
        default=DEFAULT_ALPHA,
        help=f"2-pole low-pass De-Hiss filter alpha in (0.0, 1.0]. Default: {DEFAULT_ALPHA}. Lower = stronger hiss removal.",
    )
    parser.add_argument("--no-filter", action="store_true", help="Disable the De-Hiss filter (bit-perfect passthrough).")
    parser.add_argument("--blocksize", type=int, default=DEFAULT_BLOCKSIZE, help=f"Stream block size in frames. Default: {DEFAULT_BLOCKSIZE}.")
    parser.add_argument("--prebuffer", type=int, default=DEFAULT_PREBUFFER_MS, help=f"Startup pre-buffer delay in ms. Default: {DEFAULT_PREBUFFER_MS}.")
    parser.add_argument("-v", "--version", action="version", version=f"%(prog)s {__version__}")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    if args.blocksize <= 0:
        print("[ERROR] --blocksize must be a positive integer.", file=sys.stderr)
        return 1
    if args.prebuffer < 0:
        print("[ERROR] --prebuffer must be 0 or greater.", file=sys.stderr)
        return 1
    if not args.no_filter and not (0.0 < args.alpha <= 1.0):
        print("[ERROR] --alpha must be within (0.0, 1.0].", file=sys.stderr)
        return 1

    print("=" * 72)
    print(f"  PS5 Bluetooth Audio Bridge v{__version__} (Windows WASAPI Dual-Stream)")
    print("=" * 72)

    hostapis = sd.query_hostapis()
    devices = sd.query_devices()

    wasapi_idx = find_wasapi_hostapi(hostapis)
    if wasapi_idx is None:
        print("[ERROR] Windows WASAPI host API was not found. This tool requires Windows 10/11.", file=sys.stderr)
        return 1

    inputs, outputs = list_wasapi_devices(devices, wasapi_idx)
    if not inputs or not outputs:
        print("[ERROR] Missing active WASAPI input or output audio endpoints.", file=sys.stderr)
        return 1

    rec_in, rec_out = recommend_devices(inputs, outputs)

    if args.list:
        print_wasapi_devices(inputs, outputs, rec_in, rec_out)
        return 0

    try:
        in_idx = resolve_device_arg(args.input, inputs, score_input_device) if args.input else rec_in
        out_idx = resolve_device_arg(args.output, outputs, score_output_device) if args.output else rec_out
    except ValueError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    if not args.auto and (args.input is None or args.output is None):
        print_wasapi_devices(inputs, outputs, in_idx, out_idx)
        if args.input is None:
            in_idx = prompt_device_selection("Input (PS5 AUX / Line-In)", inputs, in_idx)
        if args.output is None:
            out_idx = prompt_device_selection("Output (Bluetooth Stereo Earbuds)", outputs, out_idx)

    if in_idx is None or out_idx is None:
        print("[ERROR] Could not determine valid input/output devices.", file=sys.stderr)
        return 1

    in_dev = devices[in_idx]
    out_dev = devices[out_idx]
    in_sr = int(in_dev["default_samplerate"])
    out_sr = int(out_dev["default_samplerate"])
    in_channels = 2 if in_dev["max_input_channels"] >= 2 else 1

    print(f"\n[+] Input : [{in_idx}] {in_dev['name']} ({in_channels}ch @ {in_sr} Hz) [WASAPI]")
    print(f"[+] Output: [{out_idx}] {out_dev['name']} (2ch @ {out_sr} Hz) [WASAPI]")

    if "microphone array" in in_dev["name"].lower():
        print("[TIP] You selected a built-in Microphone Array. For AUX cable audio, switch your 3.5mm jack to 'Line In' in Realtek Audio Console.")
    if in_sr != out_sr:
        print(f"[TIP] Input ({in_sr}Hz) and output ({out_sr}Hz) sample rates differ. Resampling is active; matching both to 44100Hz in mmsys.cpl improves clarity.")

    dehiss = None if args.no_filter else DeHissFilter(alpha=args.alpha)
    resampler = AudioResampler(in_sr, out_sr) if in_sr != out_sr else None

    # Scale bounded FIFO cleanly (~4x output block size = ~46ms ceiling at 512 frames / 44.1kHz)
    max_fifo_bytes = max(4096, args.blocksize * 4 * 4)
    fifo = BoundedAudioBuffer(max_fifo_bytes)

    def in_callback(indata: Any, frames: int, time_info: Any, status: Any) -> None:
        raw = bytes(indata)
        if in_channels == 1:
            raw = mono_to_stereo(raw)
        if dehiss is not None:
            raw = dehiss.process(raw)
        if resampler is not None:
            raw = resampler.process(raw)
        fifo.write(raw)

    def out_callback(outdata: Any, frames: int, time_info: Any, status: Any) -> None:
        outdata[:] = fifo.read(len(outdata))

    in_stream = None
    out_stream = None
    try:
        in_stream = sd.RawInputStream(
            device=in_idx,
            channels=in_channels,
            samplerate=in_sr,
            blocksize=args.blocksize,
            dtype="int16",
            callback=in_callback,
        )
        out_stream = sd.RawOutputStream(
            device=out_idx,
            channels=2,
            samplerate=out_sr,
            blocksize=args.blocksize,
            dtype="int16",
            callback=out_callback,
        )

        in_stream.start()
        time.sleep(max(0, args.prebuffer) / 1000.0)
        out_stream.start()
    except Exception as exc:
        print(f"\n[ERROR] Failed to start WASAPI audio bridge: {exc}", file=sys.stderr)
        for stream in (in_stream, out_stream):
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass
        return 1

    in_lat_ms = in_stream.latency * 1000.0
    out_lat_ms = out_stream.latency * 1000.0
    total_win_ms = in_lat_ms + out_lat_ms
    filter_desc = "Disabled (Bit-Perfect)" if dehiss is None else f"2-Pole Continuous Low-Pass (alpha={args.alpha})"

    print("\n" + "-" * 72)
    print(f"  WASAPI Input Latency  : {in_lat_ms:.1f} ms")
    print(f"  WASAPI Output Latency : {out_lat_ms:.1f} ms")
    print(f"  Total Windows Overhead: {total_win_ms:.1f} ms")
    print(f"  De-Hiss Filter        : {filter_desc}")
    print("-" * 72)
    print("Audio bridge is running. Keep this window open while gaming.")
    print("Press Ctrl+C to stop.")

    seconds = 0
    try:
        while True:
            time.sleep(1)
            seconds += 1
            mins, secs = divmod(seconds, 60)
            buffered_ms = (len(fifo) / (out_sr * 4)) * 1000.0
            print(f"\rStreaming | Time: {mins:02d}:{secs:02d} | Buffer: {buffered_ms:.1f} ms", end="", flush=True)
    except KeyboardInterrupt:
        print("\n\n[+] Audio bridge stopped.")
    finally:
        for stream in (in_stream, out_stream):
            if stream is not None:
                try:
                    stream.stop()
                    stream.close()
                except Exception:
                    pass

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
