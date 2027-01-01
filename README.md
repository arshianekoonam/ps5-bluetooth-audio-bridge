# PS5 Bluetooth Audio Bridge (No Jailbreak • No Dongle)

[![Windows CI](https://github.com/arshianekoonam/ps5-bluetooth-audio-bridge/actions/workflows/ci.yml/badge.svg)](https://github.com/arshianekoonam/ps5-bluetooth-audio-bridge/actions/workflows/ci.yml)
![PS5 Compatibility](https://img.shields.io/badge/PS5-No%20Jailbreak%20Required-2EA44F)
![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-0078D6)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB)
![Audio Engine](https://img.shields.io/badge/Audio%20API-Windows%20WASAPI-2EA44F)
![License](https://img.shields.io/badge/License-MIT-yellow.svg)

**Connect Apple AirPods, Samsung Galaxy Buds, Anker Soundcore, Sony, JBL, or any standard Bluetooth headphones/earbuds to a stock PlayStation 5 (PS5 / PS5 Slim / PS5 Pro) — NO jailbreak, NO console mods, NO Sony Pulse headset, and NO USB Bluetooth dongle required.**

Sony blocks standard Bluetooth A2DP earbuds on retail PS5 consoles (and existing GitHub Bluetooth tools only work on **jailbroken** PS5s). Meanwhile, Windows' built-in *"Listen to this device"* checkbox routes DualSense AUX audio through Windows' slow legacy MME mixer (~150–200 ms delay) and amplifies cable hiss.

**PS5 Bluetooth Audio Bridge** works on **any stock, updated, PSN-online PS5** by replacing the sluggish Windows mixer with **dual independent Windows WASAPI streams** and a **continuous 2-pole IIR De-Hiss filter**, lowering Windows audio overhead to hardware-driver minimums (~40–46 ms I/O) with clean stereo sound and zero noise-gate pumping.

---

## Comparison: Why Not Payloads or Windows "Listen to this device"?

| Method | Extra Hardware Cost | Works on Stock / Online PS5? | Audio Pipeline & Lag | Background Cable Hiss |
| :--- | :--- | :--- | :--- | :--- |
| **Sony Pulse / USB Dongle** | $50 – $199+ | Yes | Direct hardware | None |
| **PS5 Jailbreak Payloads (e.g., HearBridge / BlueV)** | $0 – $15 | **No (Jailbroken firmware only)** | Direct console | None |
| **Windows "Listen to this device"** | $0 (AUX cable only) | Yes | Legacy MME (~150–200 ms delay) | Raw cable hiss amplified |
| **PS5 Bluetooth Audio Bridge** | **$0 (AUX cable only)** | **Yes (Any firmware / 100% PSN safe)** | **Dual Windows WASAPI (~40–46 ms I/O)** | **Smoothed by 2-pole De-Hiss filter** |

---

## How It Works

```text
[PS5 DualSense 3.5mm Jack]
        │  3.5mm Stereo AUX Cable (~0 ms)
        ▼
[PC 3.5mm Audio Jack (Line-In)]
        │  WASAPI RawInputStream (~22 ms hardware clock)
        ▼
[DeHissFilter (2-Pole Continuous IIR) + Bounded FIFO Buffer]
        │  Attenuates high-frequency cable sizzle without noise-gate pumping
        ▼
[WASAPI RawOutputStream (Bluetooth A2DP Stereo)]
        │  Automatically excludes low-quality "Hands-Free AG Audio"
        ▼
[AirPods / Galaxy Buds / Any Bluetooth Earbuds]
```

### Engineering Highlights
- **Dual Independent WASAPI Streams:** Analog Line-In (Realtek/onboard audio) and Bluetooth earbuds operate on separate hardware clocks. Single duplex WASAPI streams fail (`Invalid sample rate`) or silently fall back to laggy DirectSound/MME emulation. Running separate `RawInputStream` and `RawOutputStream` threads bridged by a bounded FIFO (`~46 ms` max cap + `40 ms` startup pre-buffer) prevents clock drift and underrun clicking ("Geiger counter" crackle).
- **Continuous 2-Pole IIR De-Hiss Filter:** Analog AUX inputs often introduce constant high-frequency sizzle ("hot oil" noise floor). Software noise gates cause jarring volume pumping during quiet-to-loud gunshots; a cascaded 2-pole low-pass filter (`alpha=0.52` by default) continuously removes high-frequency hiss while keeping footsteps, gunfire, and dialogue crisp.
- **Zero-Dependency Python 3.10–3.14+ Resampler:** Includes a stateful linear sample-rate converter (`AudioResampler`) that seamlessly bridges mismatched clocks (e.g., `48000 Hz` Line-In to `44100 Hz` Bluetooth SBC earbuds) without requiring deprecated `audioop` or `numpy`.
- **Smart Auto-Detection:** Filters out Windows MME/DirectSound duplicates, built-in laptop microphone arrays, HDMI displays, and low-quality Bluetooth `Hands-Free AG Audio` telephony endpoints.

---

## Supported Consoles & Earbuds

- **Consoles:** PlayStation 5 (Original, Digital Edition, PS5 Slim, PS5 Pro) with DualSense or DualSense Edge controller.
- **Earbuds & Headphones:** Works with **any** Bluetooth A2DP device paired to Windows 10/11, including Apple AirPods / AirPods Pro / AirPods Max, Samsung Galaxy Buds / Buds2 / Buds Pro, Anker Soundcore, Sony WH/WF series, JBL, Bose, Beats, Xiaomi, and QCY.

---

## Requirements

1. **PS5** + **DualSense Controller**
2. **3.5mm AUX-to-AUX Cable** (a shielded stereo TRS/TRRS cable reduces electrical noise)
3. **Windows 10 or Windows 11 PC/Laptop** with Bluetooth and a 3.5mm audio/combo jack
4. **Vendor Realtek Driver + Audio Companion App (Required for Combo-Jack Laptops!)** — Windows' built-in generic `"High Definition Audio Device"` driver usually locks single 3.5mm combo jacks to Headphone-Out only and hides **Line In**. Make sure your laptop's OEM Realtek HD Audio driver and companion app are installed (see Step 1 below).
5. **Python 3.10+** (only `sounddevice` required)

---

## Quick Start

### Option A: 1-Click Launch (Easiest — No Git Needed)
1. Download the latest release ZIP from the **[Releases page](https://github.com/arshianekoonam/ps5-bluetooth-audio-bridge/releases)** (or click **Code -> Download ZIP**).
2. Extract the folder and follow the **[Windows & PS5 Setup Steps](#windows--ps5-setup-steps-important)** below.
3. Double-click **`run_bridge.bat`** (automatically installs `sounddevice` if missing) and press **Enter** to confirm your Line-In and Bluetooth earbuds.

### Option B: Git Clone & CLI
```bash
git clone https://github.com/arshianekoonam/ps5-bluetooth-audio-bridge.git
cd ps5-bluetooth-audio-bridge
pip install -r requirements.txt
python ps5_audio_bridge.py
```

#### Example Terminal Output
```text
========================================================================
  PS5 Bluetooth Audio Bridge v1.0.0 (Windows WASAPI Dual-Stream)
========================================================================

[+] Input : [23] Line In (Realtek Audio) (2ch @ 44100 Hz) [WASAPI]
[+] Output: [18] Headphones (AirPods Pro Stereo) (2ch @ 44100 Hz) [WASAPI]

------------------------------------------------------------------------
  WASAPI Input Latency  : 22.0 ms
  WASAPI Output Latency : 23.2 ms
  Total Windows Overhead: 45.2 ms
  De-Hiss Filter        : 2-Pole Continuous Low-Pass (alpha=0.52)
------------------------------------------------------------------------
Audio bridge is running. Keep this window open while gaming.
Press Ctrl+C to stop.
Streaming | Time: 04:12 | Buffer: 23.9 ms
```

---

## Windows & PS5 Setup Steps (Important!)

Do this once so your PC captures **only clean PS5 AUX audio** (instead of your laptop's built-in room mic) and routes it **only to your Bluetooth earbuds** (instead of laptop speakers):

### 1. Install Official OEM Realtek Driver + Companion App (Combo-Jack Laptops)
Most laptops share a single 3.5mm combo jack for both headphones and input. With Microsoft's generic driver, Windows cannot switch the jack to **Line In** and defaults to your webcam **Microphone Array** (picking up room noise).
- **Dell Laptops (Latitude / XPS / Inspiron):** Download and install the official **Realtek High Definition Audio Driver** for your Service Tag from Dell Support, **plus the companion app `Waves MaxxAudio Pro`** (from the Microsoft Store or Dell Support). *Both must be installed together for jack-insertion popups to work.*
- **Lenovo / ASUS / Acer / MSI Laptops:** Install your laptop's official **Realtek HD Audio Driver** plus **Realtek Audio Console** (from the Microsoft Store) to enable Connector Retasking.
- **HP Laptops:** Install the official **Realtek HD Audio Driver** plus **HP Audio Control** / **B&O Audio Control**.
- **Desktop PCs:** Usually have a dedicated **blue Line-In jack** on the rear motherboard panel (plug straight into blue, or use Realtek Audio Console to reassign a jack to Line In).

### 2. Plug In the AUX Cable & Switch the Jack Mode to `Line In`
1. Plug one end of the AUX cable into the **bottom of your PS5 DualSense controller**, and the other end into your PC's **3.5mm jack**.
2. Wait for the **Waves MaxxAudio Pro** or **Realtek Audio Console** popup asking *"Which device did you plug in?"* and select **`Line In`** (do **not** choose *Headphones*, *Headset*, or *Mic In*).
   - *Tip: If no popup appears, open Waves MaxxAudio Pro / Realtek Audio Console and enable **"Show pop-up dialog when device is connected"** (or set the jack manually to `Line In`), then unplug and replug the cable.*

### 3. Verify Input & Output Routing in Windows (`mmsys.cpl`)
Press `Win + R`, type `mmsys.cpl`, and press **Enter**:

1. **Confirm PS5 Input (`Line In`, NOT Webcam Mic) & Disable Double-Play:**
   - Open the **Recording** tab. Verify **`Line In (Realtek Audio)`** appears and shows green signal bars when moving inside the PS5 menu.
   - Ignore **`Microphone Array`** (that is your laptop's built-in room mic—never select it in the bridge, or you will hear room echo/fan noise instead of your console!).
   - Double-click **Line In** -> open the **Listen** tab -> make sure **"Listen to this device"** is **UNCHECKED** -> click **Apply**. *(If left checked, Windows plays the sound twice with sluggish ~150 ms lag or leaks it to laptop speakers).*
2. **Prevent Clipping & Peak-Limiter Lag (`Levels`):**
   - Still inside **Line In Properties**, open the **Levels** tab and set the slider to **70–85** (not 100). Setting Line-In to 100% can clip loud gunshots and trigger Windows' hidden lookahead limiter buffer (~30–50 ms extra delay). Set controller headphone volume on PS5 to ~80–90%, and adjust listening volume using Windows Master / earbuds controls.
3. **Lock Output to Bluetooth Earbuds ONLY (`Playback`):**
   - Open the **Playback** tab, select your Bluetooth earbuds' **`Stereo`** entry (e.g., `Headphones (AirPods Pro Stereo)`), and click **Set Default**.
   - Avoid `Hands-Free AG Audio` and ensure the bridge script picks your Bluetooth `Stereo` ID—**not** `Speakers / Headphones (Realtek Audio)`—so game sound never blasts out of the laptop speakers. *(The bridge also captures strictly from `Line In`, never `Stereo Mix`, so Windows desktop notifications and laptop audio stay isolated from the stream).*
4. **Match Sample Rates (`44100 Hz`) for Bit-Perfect Clarity:**
   - Under the **Advanced** tab on both **Line In** (Recording) and your **Bluetooth Stereo Headphones** (Playback), select **2 channel, 16 bit, 44100 Hz (CD Quality)** if available so zero resampling is needed.

### 4. Enable PS5 3D Audio
- On your PS5, go to **Settings > Sound > Audio Output > Headphones** and turn **On** **Enable 3D Audio for Headphones** (keep *Audio Focus* disabled for open-world/immersive games like GTA).

---

## CLI Options

| Flag | Description | Default |
| :--- | :--- | :--- |
| `-l`, `--list` | List all Windows WASAPI input and output endpoints with IDs | — |
| `-i`, `--input` | Input device ID or name substring (e.g., `"Line In"`) | Auto-detected |
| `-o`, `--output` | Output device ID or name substring (e.g., `"AirPods"`) | Auto-detected |
| `-y`, `--auto` | Start immediately with recommended WASAPI devices | `False` |
| `--alpha` | 2-pole De-Hiss low-pass cutoff `(0.0, 1.0]` (lower = stronger filtering) | `0.52` |
| `--no-filter` | Disable the De-Hiss filter completely (raw passthrough) | `False` |
| `--blocksize` | Audio buffer block size in frames | `512` |
| `--prebuffer` | Startup pre-buffer cushion in ms | `40` |

```bash
# List all WASAPI devices
python ps5_audio_bridge.py --list

# One-click auto-start with recommended devices
python ps5_audio_bridge.py --auto

# Select earbuds by name with stronger hiss filtering
python ps5_audio_bridge.py --input "Line In" --output "AirPods" --alpha 0.40

# Pure bit-perfect passthrough (no filter)
python ps5_audio_bridge.py --auto --no-filter
```

---

## FAQ & Troubleshooting

<details>
<summary><strong>Does my PS5 need to be jailbroken? Is this safe for PSN online play?</strong></summary>

**No jailbreak is required**, and it is **100% safe for PSN and latest PS5 firmware**. Your PS5 sees a standard 3.5mm wired headset plugged into the DualSense controller—no console software, payloads, or firmware modifications are involved.

</details>

<details>
<summary><strong>Why is there still a slight wireless delay compared to watching YouTube on my phone?</strong></summary>

Phone apps (YouTube, Netflix, Spotify video) use **A/V sync compensation**—they intentionally delay video frames by ~100–200 ms to match your earbuds' wireless Bluetooth encoding delay. Live console games cannot delay video frames in advance. This tool removes Windows' software mixer bottleneck (~150–200 ms down to hardware WASAPI I/O minimums), leaving only the physical Bluetooth radio latency built into your earbuds (~80–120 ms on standard SBC/AAC).

</details>

<details>
<summary><strong>I hear clicking / crackling ("Geiger counter" sound)</strong></summary>

That happens from buffer underruns when `--blocksize` or `--prebuffer` is too aggressive for your PC's clock stability. Keep the defaults (`--blocksize 512 --prebuffer 40`), or bump `--blocksize 768` on heavily loaded laptops.

</details>

<details>
<summary><strong>I hear constant buzzing or sizzling noise in silent game menus</strong></summary>

Analog AUX cables can pick up ground-loop interference from laptop chargers or unshielded wires. Try:
1. Lowering `--alpha` slightly (e.g., `python ps5_audio_bridge.py --alpha 0.40`).
2. Lowering Windows **Line In -> Levels** to `65–75` while keeping PS5 controller volume at `90%`.
3. Testing briefly with the laptop unplugged from AC power to check for charger ground-loop hum.

</details>

<details>
<summary><strong>I hear room noise / my laptop microphone instead of PS5 audio (or no "Line In" device appears)</strong></summary>

Windows' built-in generic audio driver locks single 3.5mm combo jacks to output-only mode and falls back to the laptop's webcam `Microphone Array`. You **must** install your laptop's OEM **Realtek HD Audio Driver** plus its audio companion app (**Waves MaxxAudio Pro** for Dell, **Realtek Audio Console** for Lenovo/ASUS/Acer, or **HP Audio Control** for HP), replug the AUX cable, and select **`Line In`** when prompted by the popup dialog. Then run `python ps5_audio_bridge.py --list` to confirm `Line In (Realtek Audio)` is selected.

</details>

<details>
<summary><strong>Audio sounds robotic / muffled / mono ("Hands-Free AG Audio")</strong></summary>

Bluetooth headsets expose two profiles on Windows: low-bandwidth mono `Hands-Free AG Audio` (used for calls) and high-quality `Stereo`. This script automatically rejects `Hands-Free` endpoints—run `python ps5_audio_bridge.py --list` to verify your `Stereo` endpoint is selected, and make sure the earbuds' microphone isn't active in Discord/Zoom at the same time.

</details>

---

## Contributing & Support

Found this useful and saved yourself from buying a PS5 Bluetooth dongle? **Drop a Star ⭐** so other PlayStation players can find it!

Pull requests and hardware test reports (new laptops, earbuds, or WASAPI quirks) are always welcome.

---

## License

MIT License — see [LICENSE](LICENSE).
