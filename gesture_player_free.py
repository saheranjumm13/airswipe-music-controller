"""
AirSwipe Music Controller - FREE version (no Spotify API, no Premium needed)

Sends Windows media keys, so it controls whatever is playing:
the Spotify desktop app, YouTube in the browser, VLC, etc.

Gestures (one hand, mirrored webcam view):
  Fist                      -> play / pause
  Open palm swipe right     -> next track
  Open palm swipe left      -> previous track
  Thumb + index pinch       -> system volume (other 3 fingers folded)

Run:   python gesture_player_free.py --debug
Quit:  press q in the video window
"""
import argparse
import ctypes
import time
from collections import deque

import cv2
import mediapipe as mp
import numpy as np

# ---------------- settings ----------------
TOGGLE_COOLDOWN = 0.8
SWIPE_COOLDOWN = 1.0
SWIPE_WINDOW = 0.45
SWIPE_DISTANCE = 0.20
FIST_FRAMES = 5
VOLUME_SEND_EVERY = 0.4
SMOOTHING = 0.15
VOLUME_STEP = 2           # Windows changes volume by 2% per key press

# Windows virtual-key codes for media keys
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF
VK_NEXT = 0xB0
VK_PREV = 0xB1
VK_PLAY_PAUSE = 0xB3
KEYEVENTF_KEYUP = 0x0002


def press(vk):
    ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
    ctypes.windll.user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)


mp_hands = mp.solutions.hands
mp_draw = mp.solutions.drawing_utils
TIPS = [8, 12, 16, 20]
PIPS = [6, 10, 14, 18]


def finger_states(lm):
    return [lm[t].y < lm[p].y for t, p in zip(TIPS, PIPS)]


def pinch_ratio(lm):
    d = np.hypot(lm[4].x - lm[8].x, lm[4].y - lm[8].y)
    palm = np.hypot(lm[0].x - lm[9].x, lm[0].y - lm[9].y) + 1e-6
    return d / palm


def draw_ui(frame, volume, label, cooldown_left):
    h, w = frame.shape[:2]
    cv2.putText(frame, f"{int(volume)} %", (w - 190, 32),
                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    cv2.rectangle(frame, (w - 120, 14), (w - 10, 38), (60, 60, 60), -1)
    cv2.rectangle(frame, (w - 120, 14),
                  (w - 120 + int(110 * volume / 100), 38), (0, 220, 0), -1)
    if label:
        cv2.putText(frame, label, (20, 90), cv2.FONT_HERSHEY_SIMPLEX,
                    1.0, (255, 220, 0), 3)
    if cooldown_left > 0:
        cv2.putText(frame, f"Cooldown: {cooldown_left:.1f}s", (20, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 220, 0), 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--start-volume", type=int, default=50,
                    help="your current system volume %% (for the on-screen bar)")
    args = ap.parse_args()

    def log(msg):
        if args.debug:
            print(f"[GESTURE] {msg}", flush=True)

    volume = float(args.start_volume)       # smoothed on-screen value
    last_sent_volume = int(volume)          # what we think the system is at

    cap = cv2.VideoCapture(args.camera)
    hands = mp_hands.Hands(max_num_hands=1, min_detection_confidence=0.7,
                           min_tracking_confidence=0.6)

    x_hist = deque()
    fist_count = 0
    last_toggle = last_swipe = last_vol_sent = 0.0
    label, label_until = "", 0.0

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frame = cv2.flip(frame, 1)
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

            # fist -> play/pause
            fist_count = fist_count + 1 if is_fist else 0
            if fist_count == FIST_FRAMES and now - last_toggle > TOGGLE_COOLDOWN:
                last_toggle = now
                press(VK_PLAY_PAUSE)
                log("fist -> toggle play/pause")
                label, label_until = "PLAY / PAUSE", now + 1

            # pinch -> volume
            if is_pinch_pose:
                r = pinch_ratio(lm)
                target = float(np.clip((r - 0.2) / 1.0 * 100, 0, 100))
                volume += (target - volume) * SMOOTHING
                label, label_until = f"VOLUME {int(volume)}%", now + 0.3
                diff = int(volume) - last_sent_volume
                if abs(diff) >= VOLUME_STEP and now - last_vol_sent > VOLUME_SEND_EVERY:
                    steps = min(abs(diff) // VOLUME_STEP, 10)
                    key = VK_VOLUME_UP if diff > 0 else VK_VOLUME_DOWN
                    for _ in range(steps):
                        press(key)
                    last_sent_volume += steps * VOLUME_STEP * (1 if diff > 0 else -1)
                    last_vol_sent = now
                    log(f"volume -> {last_sent_volume}%")

            # open palm swipe -> next / previous
            if is_palm:
                x_hist.append((now, lm[0].x))
                while x_hist and now - x_hist[0][0] > SWIPE_WINDOW:
                    x_hist.popleft()
                if len(x_hist) > 3 and now - last_swipe > SWIPE_COOLDOWN:
                    dx = x_hist[-1][1] - x_hist[0][1]
                    if dx > SWIPE_DISTANCE:
                        last_swipe = now
                        x_hist.clear()
                        press(VK_NEXT)
                        log("swipe right -> next track")
                        label, label_until = "NEXT >>", now + 1
                    elif dx < -SWIPE_DISTANCE:
                        last_swipe = now
                        x_hist.clear()
                        press(VK_PREV)
                        log("swipe left -> previous track")
                        label, label_until = "<< PREV", now + 1
            else:
                x_hist.clear()
        else:
            fist_count = 0
            x_hist.clear()

        cooldown_left = max(0.0, TOGGLE_COOLDOWN - (now - last_toggle))
        draw_ui(frame, volume, label if now < label_until else "", cooldown_left)
        cv2.imshow("Gesture Player (free)", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
