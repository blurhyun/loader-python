import cv2
import mediapipe as mp
import ctypes
import math
import sys
import time

CAMERA_INDEX = 0
CLICK_HOLD_SECONDS = 0.18
CLICK_RELEASE_SECONDS = 0.20
CURSOR_SMOOTHING = 0.35
ACTIVE_MARGIN = 0.15


def distance(a, b):
    return math.hypot(a.x - b.x, a.y - b.y)


def finger_extended(points, mcp, pip, tip):
    joint = points[pip]
    base = points[mcp]
    end = points[tip]
    ax, ay = base.x - joint.x, base.y - joint.y
    bx, by = end.x - joint.x, end.y - joint.y
    length = math.hypot(ax, ay) * math.hypot(bx, by)
    return (
        length > 1e-8
        and (ax * bx + ay * by) / length < -0.8
        and distance(end, points[0]) > distance(joint, points[0])
    )


def recognize_gesture(points):
    palm_size = distance(points[0], points[9])
    if palm_size < 1e-6:
        return "PAUSED"
    index, middle, ring, pinky = (
        finger_extended(points, *joints)
        for joints in ((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20))
    )
    # Require the pinch to be beyond the knuckle so a closed fist is not a click.
    if (
        distance(points[4], points[8]) < palm_size * 0.30
        and distance(points[8], points[0]) > distance(points[5], points[0]) * 1.05
    ):
        return "LEFT CLICK"
    if index and middle and not ring and not pinky:
        return "RIGHT CLICK"
    if index and not middle and not ring and not pinky:
        return "MOVE"
    return "PAUSED"


class WindowsMouse:
    """Use the Windows mouse API without requiring an extra package."""

    def __init__(self):
        if sys.platform != "win32":
            raise RuntimeError("Mouse control in this script requires Windows.")
        self.api = ctypes.windll.user32
        self.api.SetProcessDPIAware()
        self.width = self.api.GetSystemMetrics(0)
        self.height = self.api.GetSystemMetrics(1)

    def move(self, x, y):
        self.api.SetCursorPos(round(x), round(y))

    def click(self, button):
        down, up = (0x0002, 0x0004) if button == "left" else (0x0008, 0x0010)
        self.api.mouse_event(down, 0, 0, 0, 0)
        self.api.mouse_event(up, 0, 0, 0, 0)


class GestureController:
    def __init__(self, mouse):
        self.mouse = mouse
        self.cursor = None
        self.candidate = None
        self.candidate_since = 0.0
        self.release_since = None
        self.click_armed = True

    def update(self, gesture, tip=None, now=None):
        now = time.monotonic() if now is None else now
        if gesture != self.candidate:
            self.candidate = gesture
            self.candidate_since = now

        if gesture in ("LEFT CLICK", "RIGHT CLICK"):
            self.release_since = None
            self.cursor = None
            if self.click_armed and now - self.candidate_since >= CLICK_HOLD_SECONDS:
                self.mouse.click("left" if gesture == "LEFT CLICK" else "right")
                self.click_armed = False
            return

        # Tracking loss cancels a pending click but cannot re-arm a held gesture.
        if gesture == "NO HAND":
            self.release_since = None
        else:
            if self.release_since is None:
                self.release_since = now
            if now - self.release_since >= CLICK_RELEASE_SECONDS:
                self.click_armed = True

        if gesture != "MOVE" or tip is None:
            self.cursor = None
            return
        x = min(1.0, max(0.0, (tip.x - ACTIVE_MARGIN) / (1 - 2 * ACTIVE_MARGIN)))
        y = min(1.0, max(0.0, (tip.y - ACTIVE_MARGIN) / (1 - 2 * ACTIVE_MARGIN)))
        target = (x * (self.mouse.width - 1), y * (self.mouse.height - 1))
        if self.cursor is None:
            self.cursor = target
        else:
            # Suppress small shakes while keeping the original response for larger moves.
            dx, dy = target[0] - self.cursor[0], target[1] - self.cursor[1]
            offset = math.hypot(dx, dy) * 1080 / self.mouse.height
            if offset < 3:
                return
            smoothing = CURSOR_SMOOTHING * min(1.0, max(0.35, offset / 30))
            self.cursor = tuple(
                old + smoothing * (new - old)
                for old, new in zip(self.cursor, target)
            )
        self.mouse.move(*self.cursor)


def main():
    mouse = WindowsMouse()
    controller = GestureController(mouse)
    cap = cv2.VideoCapture(CAMERA_INDEX)
    try:
        if not cap.isOpened():
            print(f"ERROR: Cannot open camera {CAMERA_INDEX}.")
            print("Connect a webcam and close other apps using the camera.")
            print("Check Windows Settings > Privacy & security > Camera")
            print("and allow desktop apps to access your camera.")
            print("If you use another camera, change CAMERA_INDEX in this file.")
            return 1

        mp_hands = mp.solutions.hands
        mp_draw = mp.solutions.drawing_utils
        with mp_hands.Hands(
            max_num_hands=1,
            min_detection_confidence=0.7,
            min_tracking_confidence=0.7
        ) as hands:
            print("Hand mouse started. Focus the camera window and press Esc or Q to quit.")
            print("Index: move | Thumb/index pinch: left click | Index + middle: right click")
            print("Fist or no hand: pause. Release a click gesture before clicking again.")
            while True:
                ret, frame = cap.read()
                if not ret or frame is None:
                    print("ERROR: Cannot read a frame from the camera. Check its connection.")
                    return 1

                frame = cv2.flip(frame, 1)
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                results = hands.process(rgb)

                gesture = "NO HAND"
                tip = None
                if results.multi_hand_landmarks:
                    for hand in results.multi_hand_landmarks:
                        mp_draw.draw_landmarks(
                            frame,
                            hand,
                            mp_hands.HAND_CONNECTIONS
                        )
                        # Correct the aspect ratio for gesture geometry.
                        aspect = frame.shape[1] / frame.shape[0]
                        points = [
                            type(point)(x=point.x * aspect, y=point.y, z=point.z)
                            for point in hand.landmark
                        ]
                        gesture = recognize_gesture(points)
                        tip = hand.landmark[8]

                # A global emergency exit still works when another app has focus.
                if mouse.api.GetAsyncKeyState(0x1B) & 0x8000:
                    break
                controller.update(gesture, tip)
                cv2.putText(frame, f"Mode: {gesture}", (12, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                cv2.putText(frame, "Index: move | Pinch: left | Two fingers: right", (12, 58),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
                cv2.putText(frame, "Fist: pause | Esc: quit", (12, 80),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)

                cv2.imshow("Hand Tracking", frame)

                if cv2.waitKey(1) & 0xFF in (27, ord("q")):
                    break
                if cv2.getWindowProperty("Hand Tracking", cv2.WND_PROP_VISIBLE) < 1:
                    break
        return 0
    finally:
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    raise SystemExit(main())
