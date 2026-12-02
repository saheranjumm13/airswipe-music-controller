"""
AirSwipe Music Controller - gesture_spotify_player.py

Gestures (one hand, mirrored webcam view):
  Fist                      -> toggle play / pause
  Open palm swipe right     -> next track
  Open palm swipe left      -> previous track
  Thumb + index pinch       -> volume (other 3 fingers folded)
                               wider gap = louder

Run:   python gesture_spotify_player.py --debug
Quit:  press q in the video window
"""
import argparse
import os
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor

import cv2
import mediapipe as mp
import numpy as np
import spotipy
from spotipy.oauth2 import SpotifyOAuth

# ---------------- settings ----------------
TOGGLE_COOLDOWN = 0.8     # seconds between play/pause toggles
SWIPE_COOLDOWN = 1.0      # seconds between track changes
SWIPE_WINDOW = 0.45       # seconds of history used to detect a swipe
SWIPE_DISTANCE = 0.30     # fraction of frame width the hand must travel
FIST_FRAMES = 5           # frames the fist must be held before firing
VOLUME_SEND_EVERY = 0.4   # seconds between volume API calls
SMOOTHING = 0.25          # 0..1, lower = smoother volume

mp_hands = mp.solutions.hands
mp_draw = mp.solutions.drawing_utils

TIPS = [8, 12, 16, 20]    # index, middle, ring, pinky fingertips
PIPS = [6, 10, 14, 18]    # their middle joints


def finger_states(lm):
    """Return [index, middle, ring, pinky] -> True if the finger is extended."""
    return [lm[t].y < lm[p].y for t, p in zip(TIPS, PIPS)]


def pinch_ratio(lm):
    """Thumb-tip to index-tip distance divided by palm size (scale independent)."""
    d = np.hypot(lm[4].x - lm[8].x, lm[4].y - lm[8].y)
    palm = np.hypot(lm[0].x - lm[9].x, lm[0].y - lm[9].y) + 1e-6
    return d / palm


def draw_ui(frame, volume, label, cooldown_left):
    h, w = frame.shape[:2]
    # volume bar
    cv2.putText(frame, f"{int(volume)} %", (w - 190, 32),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    cv2.rectangle(frame, (w - 120, 14), (w - 10, 38), (60, 60, 60), -1)
    cv2.rectangle(frame, (w - 120, 14),
                  (w - 120 + int(110 * volume / 100), 38), (0, 220, 0), -1)
    # gesture label
    if label:
        cv2.putText(frame, label, (20, 90), cv2.FONT_HERSHEY_SIMPLEX,
                    1.0, (255, 220, 0), 3)
    if cooldown_left > 0:
        cv2.putText(frame, f"Cooldown: {cooldown_left:.1f}s", (20, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 220, 0), 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--debug", action="store_true", help="print gestures")
    ap.add_argument("--camera", type=int, default=0)
    args = ap.parse_args()

    def log(msg):
        if args.debug:
            print(f"[GESTURE] {msg}", flush=True)

    # Spotify auth: set SPOTIPY_CLIENT_ID, SPOTIPY_CLIENT_SECRET,
    # SPOTIPY_REDIRECT_URI as environment variables first.
    sp = spotipy.Spotify(auth_manager=SpotifyOAuth(
        scope="user-modify-playback-state user-read-playback-state"))
    pool = ThreadPoolExecutor(max_workers=2)  # keeps API calls off the video loop

    def toggle_play():
        try:
            pb = sp.current_playback()
            if pb and pb.get("is_playing"):
                sp.pause_playback()
            else:
                sp.start_playback()
        except Exception as e:
            print("Spotify error:", e)

    def safe(fn, *a):
        def run():
            try:
                fn(*a)
            except Exception as e:
                print("Spotify error:", e)
        pool.submit(run)

    # initial volume
    volume = 50.0
    try:
        pb = sp.current_playback()
        if pb and pb.get("device"):
            volume = float(pb["device"]["volume_percent"] or 50)
    except Exception:
        pass
    last_sent_volume = int(volume)

    cap = cv2.VideoCapture(args.camera)
    hands = mp_hands.Hands(max_num_hands=1, min_detection_confidence=0.7,
                           min_tracking_confidence=0.6)

    x_hist = deque()           # (time, wrist_x)
    fist_count = 0
    last_toggle = last_swipe = last_vol_sent = 0.0
    label, label_until = "", 0.0

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frame = cv2.flip(frame, 1)  # mirror so right = right
        res = hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        now = time.time()

        if res.multi_hand_landmarks:
            hand = res.multi_hand_landmarks[0]
            mp_draw.draw_landmarks(frame, hand, mp_hands.HAND_CONNECTIONS)
            lm = hand.landmark
            idx, mid, ring, pinky = finger_states(lm)
            n_up = sum([idx, mid, ring, pinky])

            is_fist = n_up == 0
            is_palm = n_up == 4
            is_pinch_pose = idx and not (mid or ring or pinky)

            # --- fist: toggle play/pause ---
            fist_count = fist_count + 1 if is_fist else 0
            if fist_count == FIST_FRAMES and now - last_toggle > TOGGLE_COOLDOWN:
                last_toggle = now
                safe(toggle_play)
                log("fist -> toggle play/pause")
                label, label_until = "PLAY / PAUSE", now + 1

            # --- pinch: volume ---
            if is_pinch_pose:
                r = pinch_ratio(lm)
                target = float(np.clip((r - 0.2) / 1.0 * 100, 0, 100))
                volume += (target - volume) * SMOOTHING
                label, label_until = f"VOLUME {int(volume)}%", now + 0.3
                if (abs(int(volume) - last_sent_volume) >= 3
                        and now - last_vol_sent > VOLUME_SEND_EVERY):
                    last_sent_volume = int(volume)
                    last_vol_sent = now
                    safe(sp.volume, last_sent_volume)
                    log(f"volume -> {last_sent_volume}%")

            # --- open palm swipe: next / previous ---
            if is_palm:
                x_hist.append((now, lm[0].x))
                while x_hist and now - x_hist[0][0] > SWIPE_WINDOW:
                    x_hist.popleft()
                if len(x_hist) > 3 and now - last_swipe > SWIPE_COOLDOWN:
                    dx = x_hist[-1][1] - x_hist[0][1]
                    if dx > SWIPE_DISTANCE:
                        last_swipe = now
                        x_hist.clear()
                        safe(sp.next_track)
                        log("swipe right -> next track")
                        label, label_until = "NEXT >>", now + 1
                    elif dx < -SWIPE_DISTANCE:
                        last_swipe = now
                        x_hist.clear()
                        safe(sp.previous_track)
                        log("swipe left -> previous track")
                        label, label_until = "<< PREV", now + 1
            else:
                x_hist.clear()
        else:
            fist_count = 0
            x_hist.clear()

        cooldown_left = max(0.0, TOGGLE_COOLDOWN - (now - last_toggle))
        draw_ui(frame, volume, label if now < label_until else "", cooldown_left)
        cv2.imshow("Gesture Spotify Player", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()