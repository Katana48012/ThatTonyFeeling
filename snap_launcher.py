import sounddevice as sd
import numpy as np
import time
import subprocess
import os
import sys

# --- CONFIGURATION ---
THRESHOLD = 40.0        # Adjust based on your mic sensitivity / ambient noise
SNAP_WINDOW = 1.0       # Seconds allowed between the two snaps
SPOTIFY_TRACK_URI = "spotify:track:39shmbIHICJ2Wxnk1fPSdz"   # Forces the desktop app

# Common Opera GX install locations (checked in order)
OPERA_GX_PATHS = [
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\Opera GX\launcher.exe"),
    r"C:\Program Files\Opera GX\launcher.exe",
    r"C:\Program Files (x86)\Opera GX\launcher.exe",
]

# --- STATE VARIABLES ---
snap_count = 0
last_snap_time = 0


# ---------------------------------------------------------------------------
# Window tiling
# Each app gets one quadrant:  VS Code   → top-left
#                               Spotify  → top-right
#                               CMD      → bottom-left
#                               Opera GX → bottom-right
# ---------------------------------------------------------------------------
TILE_PS = r"""
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Win32 {
    [DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr hWnd, int X, int Y, int nWidth, int nHeight, bool bRepaint);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
}
"@

Add-Type -AssemblyName System.Windows.Forms
$b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$hw = [int]($b.Width  / 2)
$hh = [int]($b.Height / 2)

# process-name -> [X, Y]  quadrant origin
$layout = @{
    "Code"    = @(0,   0  )   # VS Code    - top-left
    "Spotify" = @($hw, 0  )   # Spotify    - top-right
    "cmd"     = @(0,   $hh)   # CMD        - bottom-left
    "opera"   = @($hw, $hh)   # Opera GX   - bottom-right
}

$SW_RESTORE = 9
$retries = 6          # up to ~6 s total
for ($i = 0; $i -lt $retries; $i++) {
    $pending = @()
    foreach ($name in $layout.Keys) {
        $proc = Get-Process -Name $name -ErrorAction SilentlyContinue |
                Where-Object { $_.MainWindowHandle -ne 0 } |
                Select-Object -First 1
        if ($proc) {
            $x, $y = $layout[$name]
            [Win32]::ShowWindow($proc.MainWindowHandle, $SW_RESTORE) | Out-Null
            [Win32]::MoveWindow($proc.MainWindowHandle, $x, $y, $hw, $hh, $true) | Out-Null
        } else {
            $pending += $name
        }
    }
    if ($pending.Count -eq 0) { break }
    Start-Sleep -Seconds 1
}
"""


def tile_windows():
    """Position the four app windows into screen quadrants via PowerShell."""
    print(" -> Tiling windows...")
    subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", TILE_PS],
        shell=False,
        creationflags=subprocess.CREATE_NO_WINDOW,  # run silently
    )


def trigger_actions():
    print("\n[+] Double snap detected! Launching payload...")

    # 1. Spotify - spotify: URI opens the desktop app directly
    print(" -> Starting Spotify...")
    try:
        os.startfile(SPOTIFY_TRACK_URI)
    except Exception as e:
        print(f"    Couldn't open Spotify: {e}")

    # 2. VS Code
    print(" -> Starting VS Code...")
    try:
        subprocess.Popen(["code"], shell=True)
    except Exception as e:
        print(f"    Couldn't open VS Code: {e}")

    # 3. Command Prompt
    print(" -> Starting Command Prompt...")
    try:
        subprocess.Popen(["start", "cmd"], shell=True)
    except Exception as e:
        print(f"    Couldn't open CMD: {e}")

    # 4. Opera GX - search known install paths
    print(" -> Starting Opera GX...")
    opera_launched = False
    for path in OPERA_GX_PATHS:
        if os.path.exists(path):
            subprocess.Popen([path])
            opera_launched = True
            print(f"    Found Opera GX at: {path}")
            break
    if not opera_launched:
        print("    Couldn't find Opera GX - check your install path.")

    # 5. Give windows a moment to spawn, then tile them
    time.sleep(2)
    tile_windows()

    print("\n[+] All done. Shutting down listener. Peace out!")
    sys.exit(0)


# ---------------------------------------------------------------------------
# Audio detection
# ---------------------------------------------------------------------------

def audio_callback(indata, frames, time_info, status):
    global snap_count, last_snap_time

    if status:
        print(status)

    volume_norm = np.linalg.norm(indata) * 10

    if volume_norm > THRESHOLD:
        current_time = time.time()

        if current_time - last_snap_time > 0.3:          # debounce
            if snap_count == 0 or (current_time - last_snap_time <= SNAP_WINDOW):
                snap_count += 1
                last_snap_time = current_time
                print(f"[*] Snap {snap_count} detected! (volume: {volume_norm:.2f})")

                if snap_count == 2:
                    trigger_actions()
            else:
                print("[-] Too slow - resetting count.")
                snap_count = 1
                last_snap_time = current_time


def main():
    print("Microphone is live. Listening for double snaps... (Ctrl+C to stop)")
    print(f"Threshold: {THRESHOLD}\n")

    with sd.InputStream(callback=audio_callback, channels=1, samplerate=44100):
        while True:
            time.sleep(0.1)


if __name__ == "__main__":
    main()