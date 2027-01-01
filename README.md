# PS5 Bluetooth Audio Bridge (Windows WASAPI)

Use **any Bluetooth headphones or earbuds** (Apple AirPods, Samsung Galaxy Buds, Anker Soundcore, Sony, JBL, QCY, etc.) with your **PlayStation 5**—without buying official Sony PlayStation headsets or dedicated USB wireless dongles.

> **How it beats standard Bluetooth workarounds:** Instead of relying on Windows' sluggish *"Listen to this device"* checkbox (which routes through legacy MME buffers and adds ~150–200 ms of delay), this bridge creates **dual independent Windows WASAPI streams** with a tight FIFO cushion (~40 ms pre-buffer) and a continuous **2-pole IIR De-Hiss filter** to suppress analog AUX cable noise cleanly.

---

## Why This Exists

Sony blocks standard Bluetooth A2DP audio pairing on the PS5, forcing players toward proprietary headsets (Pulse 3D / Pulse Explore) or external USB transmitters.

A common free workaround is plugging an AUX cable from the DualSense controller into a Windows laptop and enabling **"Listen to this device"**, which introduces noticeable audio lag during gunfights and footsteps. **PS5 Bluetooth Audio Bridge** bypasses that Windows mixer bottleneck directly via PortAudio/WASAPI.

---

## Signal Architecture

```text
[PS5 DualSense 3.5mm Jack]
        │  (3.5mm Stereo AUX Cable — ~0 ms)
        ▼
[PC 3.5mm Jack (Line-In)]
        │  (Windows WASAPI RawInputStream — ~22 ms hardware clock)
        ▼
[DeHissFilter (2-Pole IIR) + Bounded FIFO Buffer]
        │  (Continuous high-freq sizzle attenuation, no noise-gate pumping)
        ▼
[Windows WASAPI RawOutputStream (Bluetooth Stereo Profile)]
        │  (Bluetooth A2DP)
        ▼
[Your Bluetooth Earbuds / Headphones]
```

### Key Engineering Details
- **Dual Independent WASAPI Streams:** Analog Line-In (Realtek/onboard audio) and Bluetooth A2DP outputs run on separate hardware clocks, so single duplex WASAPI streams fail (`Invalid sample rate`) or fall back to high-latency MME/DirectSound emulation. Dual `RawInputStream` + `RawOutputStream` bridged by a bounded thread-safe FIFO avoids both pitfalls.
- **2-Pole Continuous De-Hiss Filter:** Analog AUX inputs often introduce constant high-frequency sizzle ("hot oil" hiss). Noise gates cause distracting volume pumping during gunshots; a continuous 2-pole cascaded IIR low-pass filter (`alpha=0.52` default) attenuates high-frequency cable hiss cleanly with negligible CPU cost.
- **Zero-Dependency Stateful Resampler:** Handles mismatched device sample rates (e.g., `48000 Hz` Line-In to `44100 Hz` Bluetooth SBC earbuds) cleanly on **Python 3.10 – 3.14+** without deprecated `audioop`.
- **Automatic Hands-Free Rejection:** Automatically skips low-quality `Hands-Free AG Audio` profiles and targets the high-quality Bluetooth `Stereo` endpoint.

---

## Hardware & Software Prerequisites

1. **PS5** + **DualSense Controller**
2. **3.5mm AUX-to-AUX Cable** (a well-shielded stereo TRS/TRRS cable reduces ground-loop hiss)
3. **Windows 10 / 11 PC or Laptop** with Bluetooth and a 3.5mm audio jack (combo jacks work via driver retasking)
4. **Python 3.10 or newer**

---

## Setup Guide (Important!)

### Step 1: Connect & Retask the PC Audio Jack
1. Plug one end of the AUX cable into the **bottom of your PS5 DualSense controller**, and the other end into your PC's **3.5mm audio jack**.
2. On laptops with a single combo jack (like Dell/HP/Lenovo Realtek systems), open **Realtek Audio Console** when prompted and select **Line In** (instead of Headphones or Headset Mic).
3. Pair and connect your Bluetooth earbuds to Windows.

### Step 2: Configure Windows Audio (`mmsys.cpl`)
Press `Win + R`, type `mmsys.cpl`, and press Enter:

1. **Disable Windows Echo/Buffer:**
   - Go to **Recording** -> double-click **Line In** -> **Listen** tab.
   - Make sure **"Listen to this device"** is **unchecked** (otherwise you will hear doubled/laggy audio).
2. **Prevent Clipping & Windows Limiter Lag:**
   - Still inside **Line In Properties**, go to **Levels**.
   - Set the volume slider to **70–85%** (setting it to 100% can clip loud gunshots and trigger Windows' peak-limiter lookahead buffer, adding ~30–50 ms of extra lag).
   - Set DualSense headphone volume on the PS5 Quick Menu to ~80–90%.
3. **Match Sample Rates (Recommended):**
   - Check the **Advanced** tab on both **Line In** (Recording) and your **Bluetooth Stereo Headphones** (Playback).
   - Most Bluetooth SBC headsets run at **16-bit, 44100 Hz (CD Quality)**. Matching Line-In to `44100 Hz` allows pure bit-perfect transfer with zero resampling overhead.

### Step 3: PS5 Audio Tip
On your PS5, go to **Settings > Sound > Audio Output > Headphones** and make sure **Enable 3D Audio for Headphones** is turned **On** (keep **Audio Focus** disabled for immersive games like GTA).

---

## Installation & Usage

```bash
git clone https://github.com/<your-username>/ps5-bluetooth-audio-bridge.git
cd ps5-bluetooth-audio-bridge
pip install -r requirements.txt
python ps5_audio_bridge.py
```

Or simply double-click **`run_bridge.bat`** on Windows (it installs `sounddevice` automatically if missing).

### CLI Options

| Flag | Description | Default |
| :--- | :--- | :--- |
| `-l`, `--list` | List all Windows WASAPI input and output devices with IDs | — |
| `-i`, `--input` | Input device ID or name substring (e.g., `"Line In"`) | Auto-detected |
| `-o`, `--output` | Output device ID or name substring (e.g., `"AirPods"`) | Auto-detected |
| `-y`, `--auto` | Start immediately with recommended WASAPI devices (no prompt) | `False` |
| `--alpha` | 2-pole De-Hiss low-pass factor in `(0.0, 1.0]` | `0.52` |
| `--no-filter` | Disable the De-Hiss filter for pure bit-perfect passthrough | `False` |
| `--blocksize` | Stream buffer block size in frames | `512` |
| `--prebuffer` | Startup pre-buffer cushion in milliseconds | `40` |

#### Examples
```bash
# Inspect your Windows WASAPI audio device IDs
python ps5_audio_bridge.py --list

# Auto-start with recommended Line-In and Bluetooth Stereo devices
python ps5_audio_bridge.py --auto

# Select devices explicitly by name with stronger hiss filtering
python ps5_audio_bridge.py --input "Line In" --output "AirPods" --alpha 0.40

# Run completely unfiltered bit-perfect audio
python ps5_audio_bridge.py --auto --no-filter
```

---

## Realistic Latency & Troubleshooting Expectations

- **Why Bluetooth latency cannot be literally 0 ms:** This tool eliminates the ~150–200 ms Windows MME/mixer delay down to hardware driver minimums (~40–46 ms WASAPI I/O combined). Your earbuds' own wireless Bluetooth codec (typically 80–120 ms on standard SBC/AAC) remains unchanged—there is no software trick to bypass physical A2DP radio encoding on standard consumer earbuds. *(Video apps on phones hide Bluetooth delay by intentionally delaying video frames to stay in sync; live console gameplay cannot delay video).*
- **"Radioactive / Geiger counter" clicking sound:** Caused by buffer underruns if `--blocksize` or `--prebuffer` is lowered too aggressively on your hardware. Stick to the default `512` frames and `40` ms pre-buffer.
- **Persistent buzzing or sizzle in silence:** Often caused by laptop power-adapter ground loops or unshielded AUX cables. Testing briefly on laptop battery power or adjusting `--alpha` (e.g., `0.42`) helps identify and smooth it out.

---

## License

MIT License — see [LICENSE](LICENSE) for details.
