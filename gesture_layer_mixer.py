"""
AirSwipe Layer Mixer - control each instrument of a song with hand gestures.

Needs the stems made by Demucs:
    demucs -n htdemucs_6s song.mp3
which creates separated/htdemucs_6s/song/{drums,bass,guitar,piano,other,vocals}.wav

Gestures (one hand, mirrored webcam view):
  Two fingers up (index + middle)  -> POINTER: hold the fingertip over a
                                      layer box at the bottom to select it
  Thumb + index pinch              -> volume of the SELECTED layer
                                      (other 3 fingers folded)
  Fist                             -> play / pause all layers

Run:   python gesture_layer_mixer.py --debug
Quit:  press q in the video window
"""
import argparse
import os
import time

import cv2
import mediapipe as mp
import numpy as np
import pygame

# (box label, stem file). "other" is everything else, shown as Synth.
LAYERS = [
    ("Drums", "drums.wav"),
    ("Bass", "bass.wav"),
    ("Guitar", "guitar.wav"),
    ("Piano", "piano.wav"),
    ("Synth", "other.wav"),
    ("Vocals", "vocals.wav"),
]

# ---------------- settings ----------------
TOGGLE_COOLDOWN = 0.8
FIST_FRAMES = 5
HOVER_FRAMES = 4          # frames the fingertip must stay on a box to select it
SMOOTHING = 0.25
BOX_H = 70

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


def box_at(px, py, w, h, n):
    """Return the layer box index under pixel (px, py), or None."""
    if py < h - BOX_H - 30:
        return None
    return int(min(max(px // (w // n), 0), n - 1))


def draw_ui(frame, layers, sel, label, cooldown_left, playing):
    h, w = frame.shape[:2]
    n = len(layers)
    bw = w // n

    # selected layer volume (top right)
    vol = layers[sel]["vol"]
    cv2.putText(frame, f"{layers[sel]['name']} {int(vol * 100)}%", (w - 270, 32),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
    cv2.rectangle(frame, (w - 120, 14), (w - 10, 38), (60, 60, 60), -1)
    cv2.rectangle(frame, (w - 120, 14),
                  (w - 120 + int(110 * vol), 38), (0, 220, 0), -1)

    # layer boxes
    for i, L in enumerate(layers):
        x0, x1 = i * bw + 4, (i + 1) * bw - 4
        y0, y1 = h - BOX_H - 10, h - 10
        color = (60, 200, 60) if i == sel else (55, 55, 55)
        cv2.rectangle(frame, (x0, y0), (x1, y1), color, -1)
        cv2.rectangle(frame, (x0, y0), (x1, y1), (200, 200, 200), 1)
        cv2.putText(frame, L["name"], (x0 + 8, y0 + 24),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        # little volume bar inside the box
        cv2.rectangle(frame, (x0 + 8, y1 - 18), (x1 - 8, y1 - 8), (30, 30, 30), -1)
        cv2.rectangle(frame, (x0 + 8, y1 - 18),
                      (x0 + 8 + int((x1 - x0 - 16) * L["vol"]), y1 - 8),
                      (0, 230, 0), -1)

    if label:
        cv2.putText(frame, label, (20, 90), cv2.FONT_HERSHEY_SIMPLEX,
                    1.0, (255, 220, 0), 3)
    status = "PLAYING" if playing else "PAUSED"
    cv2.putText(frame, status, (20, 30), cv2.FONT_HERSHEY_SIMPLEX,
                0.6, (255, 220, 0), 2)
    if cooldown_left > 0:
        cv2.putText(frame, f"Toggle cooldown: {cooldown_left:.1f}s", (20, 56),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 220, 0), 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stems", default="separated/htdemucs_6s/song",
                    help="folder that contains the stem .wav files")
    ap.add_argument("--debug", action="store_true")
    ap.add_argument("--camera", type=int, default=0)
    args = ap.parse_args()

    def log(msg):
        if args.debug:
            print(f"[GESTURE] {msg}", flush=True)

    # ---- load stems ----
    print("Loading stems (this can take a few seconds)...")
    pygame.mixer.pre_init(44100, -16, 2, 1024)
    pygame.mixer.init()
    pygame.mixer.set_num_channels(len(LAYERS) + 2)

    layers = []
    for name, fname in LAYERS:
        path = os.path.join(args.stems, fname)
        if not os.path.isfile(path):
            print(f"  missing {path} - skipping {name}")
            continue
        layers.append({"name": name, "sound": pygame.mixer.Sound(path), "vol": 1.0})
    if not layers:
        print("No stems found. Check the --stems folder path.")
        return

    for i, L in enumerate(layers):
        L["ch"] = pygame.mixer.Channel(i)
    for L in layers:                       # start all layers together
        L["ch"].play(L["sound"], loops=-1)
    playing = True
    print("Playing. Show your hand to the camera.")

    # ---- camera + hand tracking ----
    cap = cv2.VideoCapture(args.camera)
    hands = mp_hands.Hands(max_num_hands=1, min_detection_confidence=0.7,
                           min_tracking_confidence=0.6)

    sel = 0
    hover_box, hover_count = None, 0
    fist_count = 0
    last_toggle = 0.0
    label, label_until = "", 0.0

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frame = cv2.flip(frame, 1)
        h, w = frame.shape[:2]
        res = hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        now = time.time()

        if res.multi_hand_landmarks:
            hand = res.multi_hand_landmarks[0]
            mp_draw.draw_landmarks(frame, hand, mp_hands.HAND_CONNECTIONS)
            lm = hand.landmark
            idx, mid, ring, pinky = finger_states(lm)

            is_fist = not (idx or mid or ring or pinky)
            is_pointer = idx and mid and not (ring or pinky)
            is_pinch_pose = idx and not (mid or ring or pinky)

            # fist -> play / pause all layers
            fist_count = fist_count + 1 if is_fist else 0
            if fist_count == FIST_FRAMES and now - last_toggle > TOGGLE_COOLDOWN:
                last_toggle = now
                playing = not playing
                if playing:
                    pygame.mixer.unpause()
                else:
                    pygame.mixer.pause()
                log("fist -> toggle play/pause")
                label, label_until = "PLAY" if playing else "PAUSE", now + 1

            # two fingers -> pointer selects a layer box
            if is_pointer:
                px, py = int(lm[8].x * w), int(lm[8].y * h)
                cv2.circle(frame, (px, py), 12, (0, 255, 255), 2)
                b = box_at(px, py, w, h, len(layers))
                if b is not None and b == hover_box:
                    hover_count += 1
                else:
                    hover_box, hover_count = b, 1 if b is not None else 0
                if hover_box is not None and hover_count == HOVER_FRAMES and hover_box != sel:
                    sel = hover_box
                    log(f"selected layer -> {layers[sel]['name']}")
                    label, label_until = f"SELECT {layers[sel]['name'].upper()}", now + 1
            else:
                hover_box, hover_count = None, 0

            # pinch -> volume of the selected layer
            if is_pinch_pose:
                r = pinch_ratio(lm)
                target = float(np.clip((r - 0.2) / 1.0, 0, 1))
                L = layers[sel]
                L["vol"] += (target - L["vol"]) * SMOOTHING
                L["ch"].set_volume(L["vol"])
                label, label_until = f"{L['name'].upper()} {int(L['vol'] * 100)}%", now + 0.3
                if args.debug and int(now * 4) % 4 == 0:
                    log(f"{L['name']} volume -> {int(L['vol'] * 100)}%")
        else:
            fist_count = 0
            hover_box, hover_count = None, 0

        cooldown_left = max(0.0, TOGGLE_COOLDOWN - (now - last_toggle))
        draw_ui(frame, layers, sel, label if now < label_until else "",
                cooldown_left, playing)
        cv2.imshow("AirSwipe Layer Mixer", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()
    pygame.mixer.quit()


if __name__ == "__main__":
    main()
