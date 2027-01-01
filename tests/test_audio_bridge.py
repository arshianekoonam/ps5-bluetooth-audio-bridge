import array
import math
import unittest

import ps5_audio_bridge as bridge


class TestDeHissFilter(unittest.TestCase):
    def test_alpha_validation(self) -> None:
        with self.assertRaises(ValueError):
            bridge.DeHissFilter(0.0)
        with self.assertRaises(ValueError):
            bridge.DeHissFilter(1.5)

    def test_attenuates_high_frequency_oscillation(self) -> None:
        flt = bridge.DeHissFilter(alpha=0.52)
        # Nyquist alternating signal (+10000, -10000) in stereo
        high_freq = array.array("h", [10000, 10000, -10000, -10000] * 128).tobytes()
        filtered = array.array("h")
        filtered.frombytes(flt.process(high_freq))
        peak_after = max(abs(x) for x in filtered[100:])
        self.assertLess(peak_after, 3500)

    def test_preserves_dc_and_low_frequency(self) -> None:
        flt = bridge.DeHissFilter(alpha=0.52)
        low_freq = array.array("h", [5000, -5000] * 256).tobytes()
        filtered = array.array("h")
        filtered.frombytes(flt.process(low_freq))
        self.assertGreater(filtered[-2], 4900)
        self.assertLess(filtered[-1], -4900)


class TestAudioResampler(unittest.TestCase):
    def test_passthrough_when_rates_match(self) -> None:
        resampler = bridge.AudioResampler(44100, 44100)
        raw = b"\x01\x02\x03\x04" * 10
        self.assertEqual(resampler.process(raw), raw)

    def test_downsample_48000_to_44100_continuous_across_chunks(self) -> None:
        resampler = bridge.AudioResampler(48000, 44100)
        sine = array.array("h")
        for i in range(48000):
            val = int(10000 * math.sin(2 * math.pi * 440 * i / 48000))
            sine.append(val)
            sine.append(val)

        raw = sine.tobytes()
        out = array.array("h")
        chunk_bytes = 512 * 4
        for offset in range(0, len(raw), chunk_bytes):
            out.frombytes(resampler.process(raw[offset : offset + chunk_bytes]))

        self.assertEqual(len(out) // 2, 44100)
        diffs = [abs(out[i] - out[i - 2]) for i in range(2, len(out), 2)]
        self.assertLessEqual(max(diffs), 640)

    def test_upsample_44100_to_48000_continuous_frame_count(self) -> None:
        resampler = bridge.AudioResampler(44100, 48000)
        # Stream 2 full seconds in 512-frame blocks: expect 96000 minus at most 1 lookahead sample
        raw = array.array("h", [1000, -1000] * 88200).tobytes()
        out = array.array("h")
        chunk_bytes = 512 * 4
        for offset in range(0, len(raw), chunk_bytes):
            out.frombytes(resampler.process(raw[offset : offset + chunk_bytes]))
        self.assertIn(len(out) // 2, (95999, 96000))


class TestBoundedAudioBuffer(unittest.TestCase):
    def test_overflow_caps_at_max_bytes_and_keeps_alignment(self) -> None:
        buf = bridge.BoundedAudioBuffer(max_bytes=16)
        buf.write(b"\x01" * 24)
        self.assertEqual(len(buf), 16)
        self.assertEqual(buf.read(16), b"\x01" * 16)

    def test_underrun_zero_pads(self) -> None:
        buf = bridge.BoundedAudioBuffer(max_bytes=32)
        buf.write(b"\x05\x06\x07\x08")
        self.assertEqual(buf.read(8), b"\x05\x06\x07\x08\x00\x00\x00\x00")


class TestDeviceSelection(unittest.TestCase):
    def test_recommends_line_in_and_bluetooth_stereo_over_hands_free(self) -> None:
        hostapis = [{"name": "MME"}, {"name": "Windows WASAPI"}]
        wasapi_idx = bridge.find_wasapi_hostapi(hostapis)
        self.assertEqual(wasapi_idx, 1)

        devices = [
            {"name": "Line In (Realtek Audio)", "hostapi": 0, "max_input_channels": 2, "max_output_channels": 0, "default_samplerate": 48000},
            {"name": "Microphone Array (Realtek Audio)", "hostapi": 1, "max_input_channels": 2, "max_output_channels": 0, "default_samplerate": 48000},
            {"name": "Line In (Realtek Audio)", "hostapi": 1, "max_input_channels": 2, "max_output_channels": 0, "default_samplerate": 44100},
            {"name": "Speakers / Headphones (Realtek Audio)", "hostapi": 1, "max_input_channels": 0, "max_output_channels": 2, "default_samplerate": 48000},
            {"name": "Headset (AirPods Pro Hands-Free AG Audio)", "hostapi": 1, "max_input_channels": 0, "max_output_channels": 1, "default_samplerate": 16000},
            {"name": "Headphones (AirPods Pro Stereo)", "hostapi": 1, "max_input_channels": 0, "max_output_channels": 2, "default_samplerate": 44100},
        ]

        inputs, outputs = bridge.list_wasapi_devices(devices, wasapi_idx)
        rec_in, rec_out = bridge.recommend_devices(inputs, outputs)
        self.assertEqual(rec_in, 2)
        self.assertEqual(rec_out, 5)
        self.assertEqual(bridge.resolve_device_arg("AirPods", outputs, bridge.score_output_device), 5)
        with self.assertRaises(ValueError):
            bridge.resolve_device_arg("99", outputs, bridge.score_output_device)

    def test_mono_to_stereo(self) -> None:
        mono = array.array("h", [123, -456]).tobytes()
        stereo = array.array("h")
        stereo.frombytes(bridge.mono_to_stereo(mono))
        self.assertEqual(list(stereo), [123, 123, -456, -456])


if __name__ == "__main__":
    unittest.main()
