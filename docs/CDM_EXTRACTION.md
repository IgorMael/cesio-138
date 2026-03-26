# CDM Extraction Guide — Android Studio Emulator (WSL2 + Windows)

This is a one-time process. Once you have `device.wvd`, you don't need to repeat this.

---

## Prerequisites

### On Windows (your host)
- Android Studio installed (https://developer.android.com/studio)
- Android SDK 28–33 available (API 29 recommended)
- Platform Tools installed (includes `adb`)

### On WSL2 (already done)
- keydive installed in `venv-keydive`
- frida installed in `venv-keydive`

---

## Step 1 — Create the Right Emulator in Android Studio

> **Critical**: Use a **"Google APIs"** image, NOT "Google Play". Only Google APIs images allow `adb root`.

1. Open Android Studio → **Device Manager** (right sidebar)
2. Click **"Create Device"**
3. Choose any phone (e.g., Pixel 5) → Next
4. Select **API Level 29 (Android 10.0)** → **x86_64** → **"Google APIs"** (not Google Play)
5. Click "Download" next to the image if not yet downloaded
6. Finish creating the device

---

## Step 2 — Start the Emulator and Verify ADB

In a **Windows** terminal (CMD or PowerShell):

```cmd
adb devices
```

You should see something like:
```
emulator-5554   device
```

---

## Step 3 — Connect ADB from WSL2 to the Windows Emulator

The emulator runs on Windows but we need to reach it from WSL2.

### One-time setup: Forward ADB port from Windows to WSL2

In a **Windows PowerShell (run as Administrator)**:

```powershell
netsh interface portproxy add v4tov4 listenport=5037 listenaddress=0.0.0.0 connectport=5037 connectaddress=127.0.0.1
```

This lets WSL2 talk to the Windows ADB server.
To verify the emulator is listed in Windows, run in Windows PowerShell:
```powershell
adb devices
# Should show: emulator-5554   device
```

### Connect from WSL2

```bash
# Windows host IP from WSL2
WINDOWS_IP=$(cat /etc/resolv.conf | grep nameserver | awk '{print $2}')
echo "Windows IP: $WINDOWS_IP"

# Point WSL2's adb at Windows ADB server
export ANDROID_ADB_SERVER_ADDRESS=$WINDOWS_IP
export ANDROID_ADB_SERVER_PORT=5037

adb devices
# Should show: emulator-5554   device
```

Add these exports to your `~/.bashrc` to persist them:
```bash
echo "export ANDROID_ADB_SERVER_ADDRESS=$(cat /etc/resolv.conf | grep nameserver | awk '{print $2}')" >> ~/.bashrc
echo "export ANDROID_ADB_SERVER_PORT=5037" >> ~/.bashrc
```

---

## Step 4 — Root the Emulator

```bash
adb root
# Should respond: "restarting adbd as root"

adb shell whoami
# Should respond: "root"
```

---

## Step 5 — Install frida-server on the Emulator

From WSL2, in the project directory:

```bash
cd ~/dev/pessoal/gdown

# Get the frida version matching our installed frida python package
FRIDA_VERSION=$(./venv-keydive/bin/python -c "import frida; print(frida.__version__)")
echo "Frida version: $FRIDA_VERSION"

# Download frida-server for Android x86_64
python3 -c "
import urllib.request
ver = '$(./venv-keydive/bin/python -c "import frida; print(frida.__version__)")'
url = f'https://github.com/frida/frida/releases/download/{ver}/frida-server-{ver}-android-x86_64.xz'
print('Downloading:', url)
urllib.request.urlretrieve(url, '/tmp/frida-server.xz')
print('Done')
"

# Extract
cd /tmp && xz -d frida-server.xz 2>/dev/null || unxz frida-server.xz
ls -la frida-server*
```

Then push to emulator:
```bash
adb push /tmp/frida-server /data/local/tmp/frida-server
adb shell chmod +x /data/local/tmp/frida-server

# Start frida-server in the background on the emulator
adb shell "/data/local/tmp/frida-server &"
```

---

## Step 6 — Trigger Widevine CDM

Open the **Chrome browser inside the emulator** and navigate to:

```
https://bitmovin.com/demos/drm
```

Click the play button on any of the DRM demos. This forces the Widevine CDM to initialize.

You can do this via ADB:
```bash
adb shell am start -a android.intent.action.VIEW -d "https://bitmovin.com/demos/drm" com.android.chrome
```

---

## Step 7 — Run KeyDive

From WSL2, in the project directory:

```bash
cd ~/dev/pessoal/gdown

# Set ADB to point at Windows (if not already in ~/.bashrc)
export ANDROID_ADB_SERVER_ADDRESS=$(cat /etc/resolv.conf | grep nameserver | awk '{print $2}')
export ANDROID_ADB_SERVER_PORT=5037

# Run keydive — it auto-launches DRM test in the browser (-a web)
# and extracts in WVD format (-w) for use with pywidevine
./venv-keydive/bin/keydive -s emulator-5554 -o ./cdm -w -a web
```

The `-a web` flag makes keydive automatically open `bitmovin.com/demos/drm` in the emulator's browser, so you don't have to do Step 6 manually.

This produces:
```
./cdm/
  device_client_id_blob
  device_private_key
  *.wvd   ← this is what we need
```

---

## Step 8 — Install the WVD File

```bash
cp ~/dev/pessoal/gdown/cdm/*.wvd ~/dev/pessoal/gdown/device.wvd
echo "CDM installed!"

# Verify
cd ~/dev/pessoal/gdown
./venv/bin/python -c "
from pywidevine.device import Device
d = Device.load('device.wvd')
print('CDM OK:', d.type.name, d.security_level)
"
```

---

## Troubleshooting

**"adb root" returns "adbd cannot run as root in production builds"**
→ You used a "Google Play" image. Create a new emulator with "Google APIs" image.

**WSL2 can't reach Windows ADB**
→ Try: In Windows, run `netsh interface portproxy add v4tov4 listenport=5037 listenaddress=0.0.0.0 connectport=5037 connectaddress=127.0.0.1` to expose ADB.

**frida-server crashes**
→ Make sure the frida Python version matches the frida-server binary version exactly.

**keydive outputs empty CDM**
→ Make sure the DRM demo is actively playing when keydive runs. Also try with Android 9 (API 28) emulator.

**"Error: Device is not rooted"**
→ Run `adb root` before running keydive.

---

## After CDM Extraction

Once `device.wvd` is in the project root, proceed to:
1. Investigate Globoplay's API (see REFERENCE.md — Globoplay-Specific Notes)
2. Run `python src/gdown.py <video_url>`

---

## Security Note

Keep `device.wvd` private. Do not share it or commit it to git.
It contains your device's private cryptographic key.
