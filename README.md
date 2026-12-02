# 🎵 AirSwipe Music Controller

A touch-free music controller that uses your webcam and real-time hand tracking. Control playback with simple hand gestures, with no keyboard or mouse needed.

## Features

- ✊ **Fist** to play/pause
- 👋 **Open palm swipe right / left** to go to the next / previous track
- 🤏 **Thumb + index pinch** to change the volume
- Cooldown timers so one gesture doesn't fire many times
- Live on-screen volume bar and gesture labels
- `--debug` mode that prints every gesture in the terminal

## Two versions

| File | Controls | Needs Spotify Premium? | Needs API keys? |
|---|---|---|---|
| `gesture_player_free.py` | Windows media keys (works with Spotify desktop, YouTube, VLC, etc.) | No | No |
| `gesture_spotify_player.py` | Spotify Web API | **Yes** | Yes |

Start with the **free version**. It's the easiest to run.

## Tech stack

- **Python 3.11**
- **OpenCV**: webcam capture and on-screen UI
- **MediaPipe Hands**: 21-point hand landmark tracking
- **NumPy**: gesture math
- **Spotipy**: Spotify Web API (Premium version only)

## Requirements

- Windows 10 or 11 (the free version uses Windows media keys)
- A webcam
- **Python 3.11** (MediaPipe does not support the newest Python versions)
- Good lighting, with your hand about 40-60 cm from the camera

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/saheranjumm13/airswipe-music-controller.git
cd airswipe-music-controller
```

### 2. Install Python 3.11

Download it from [python.org/downloads](https://www.python.org/downloads/) and tick **"Add python.exe to PATH"** during install.

If you use the Python install manager, run:

```bash
py install 3.11
```

### 3. Create and activate a virtual environment

Git Bash:

```bash
py -3.11 -m venv venv
source venv/Scripts/activate
```

PowerShell:

```powershell
py -3.11 -m venv venv
venv\Scripts\Activate.ps1
```

Command Prompt:

```bat
py -3.11 -m venv venv
venv\Scripts\activate.bat
```

You should now see `(venv)` at the start of your terminal line. Check the version:

```bash
python --version
```

It should say `Python 3.11.x`.


## Layer mixer (optional)

Play a song with each instrument controllable by gestures.

1. Put any song in the project folder and name it `song.mp3`.
2. Split it into stems:
```
pip install demucs soundfile
demucs -n htdemucs_6s song.mp3
```
3. Run the mixer:
```
python gesture_layer_mixer.py --debug
```

| Gesture | Action |
|---|---|
| Index + middle finger over a layer box | Select that layer |
| Thumb + index pinch | Change the selected layer's volume |
| Fist | Play / pause everything |

Songs and stems are not included in this repo (copyright and file size).

### 4. Install the libraries

```bash
pip install -r requirements.txt
```

Or install them one by one:

```bash
pip install opencv-python mediapipe==0.10.14 spotipy numpy
```

## Run the free version (recommended)

1. Open the Spotify desktop app (or any media player) and start a song.
2. Close other tabs or apps that play media, because the media keys go to the active player.
3. Run:

```bash
python gesture_player_free.py --debug
```

4. The webcam window opens. Use the gestures below.
5. Press **q** in the video window to quit.

### Options

| Option | What it does |
|---|---|
| `--debug` | Prints each gesture in the terminal |
| `--camera 1` | Use a different camera if the default shows black |
| `--start-volume 70` | Tells the on-screen bar your current system volume (default 50) |

## Gestures

| Gesture | How to do it | Action |
|---|---|---|
| Fist | Close all fingers and hold for about 0.2 seconds | Play / pause |
| Swipe right | Open palm, move quickly to the right | Next track |
| Swipe left | Open palm, move quickly to the left | Previous track |
| Pinch | Thumb and index finger out, other three folded. Widen or narrow the gap | Volume up / down |

## Run the Spotify API version (requires Premium)

Spotify only allows playback control through its API for **Premium** accounts.

### 1. Create a Spotify app

1. Go to [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard) and log in.
2. Verify your email if Spotify asks.
3. Click **Create app**, fill in a name and description.
4. Set the **Redirect URI** to exactly `http://127.0.0.1:8888/callback` and click **Add**.
5. Save, then open **Settings** and copy the **Client ID** and **Client Secret**.
6. If you get a 403 error, open **User Management** and add your Spotify account's name and email.

### 2. Set your credentials

Git Bash:

```bash
export SPOTIPY_CLIENT_ID="your_client_id"
export SPOTIPY_CLIENT_SECRET="your_client_secret"
export SPOTIPY_REDIRECT_URI="http://127.0.0.1:8888/callback"
```

PowerShell:

```powershell
$env:SPOTIPY_CLIENT_ID="your_client_id"
$env:SPOTIPY_CLIENT_SECRET="your_client_secret"
$env:SPOTIPY_REDIRECT_URI="http://127.0.0.1:8888/callback"
```

> ⚠️ **Never commit your Client Secret to GitHub.** Keep it in environment variables only. If it is ever exposed, reset it in the Spotify dashboard.

### 3. Run

Open the Spotify desktop app and play a song for a second (the API needs an active device), then:

```bash
python gesture_spotify_player.py --debug
```

On the first run, a browser opens asking you to allow access. Click **Agree**, copy the full URL from the address bar (it starts with `http://127.0.0.1:8888/callback?code=...`), paste it into the terminal, and press Enter. You only do this once.

## How it works

1. Each webcam frame is passed to MediaPipe, which returns 21 hand landmarks.
2. Gestures are classified from the finger positions:
   - **Fist:** all four fingertips are below their middle joints.
   - **Open palm:** all four fingertips are above their middle joints.
   - **Pinch:** only the index finger is extended, and the thumb-to-index distance is divided by the palm size to get the volume.
3. Swipes are detected by tracking the wrist x-position over about 0.45 seconds.
4. Cooldown timers stop a gesture from firing repeatedly.
5. Each gesture sends a media key (free version) or a Spotify API call (Premium version).

## Tuning

Edit the settings at the top of the script:

| Setting | Effect |
|---|---|
| `SWIPE_DISTANCE` | Lower (0.2) for more sensitive swipes, higher (0.4) for stricter swipes |
| `SMOOTHING` | Lower (0.15) for smoother volume |
| `FIST_FRAMES` | Higher (8) so play/pause doesn't trigger by accident |
| `TOGGLE_COOLDOWN` | Seconds between play/pause toggles |
| `SWIPE_COOLDOWN` | Seconds between track changes |

## Troubleshooting

| Problem | Fix |
|---|---|
| `No matching distribution found for mediapipe` | You are not on Python 3.11. Recreate the venv with `py -3.11 -m venv venv` |
| `ModuleNotFoundError` | The virtual environment is not active. Run the activate command again |
| Camera window is black | Try `--camera 1`, and close other apps using the camera |
| Media keys do nothing | Make sure a player is open and playing, and close other media tabs |
| Volume bar doesn't match your volume | Use `--start-volume` with your current volume |
| Swipes are missed or fire by accident | Adjust `SWIPE_DISTANCE` |
| `403 Active premium subscription required` | The Spotify API needs Premium. Use `gesture_player_free.py` instead |
| `No active device` (Spotify API) | Play a song in the Spotify desktop app first |
| `INVALID_CLIENT` | Check your Client ID, Client Secret and Redirect URI |

## Project structure

```
airswipe-music-controller/
├── gesture_player_free.py       # Free version (media keys)
├── gesture_spotify_player.py    # Spotify API version (Premium)
├── requirements.txt
├── .gitignore
└── README.md
```

## Future improvements

- Instrument layer mixer (drums, bass, guitar, piano, synth) using Demucs stems and pygame
- Two-hand control
- Custom-trained gesture classifier
- Packaged `.exe` and a settings window

## Author

Saher Anjum
