"""
PhysioLens — Camera Manager
============================
Wraps OpenCV VideoCapture.
Handles open, mirrored-read, and release cleanly.
"""

import cv2
import sys
from config import CAMERA_INDEX, CAMERA_WIDTH, CAMERA_HEIGHT, CAMERA_FPS


class CameraManager:
    """
    Manages webcam lifecycle for PhysioLens.

    Usage
    -----
        cam = CameraManager()
        cam.open()
        ok, frame = cam.read()
        cam.release()
    """

    def __init__(self):
        self._cap   = None
        self.width  = 0
        self.height = 0

    def open(self) -> bool:
        """
        Open the webcam.
        Tries DirectShow backend first (more stable on Windows 10),
        then falls back to the default OpenCV backend.
        """
        opened = False

        # DirectShow (Windows-preferred)
        cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)
        if cap.isOpened():
            self._cap = cap
            opened    = True

        # Fallback
        if not opened:
            cap = cv2.VideoCapture(CAMERA_INDEX)
            if cap.isOpened():
                self._cap = cap
                opened    = True

        if not opened:
            print("[ERROR] Cannot open webcam.")
            print("        Make sure no other app is using it.")
            print("        Try changing CAMERA_INDEX = 1 in config.py")
            sys.exit(1)

        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH,  CAMERA_WIDTH)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
        self._cap.set(cv2.CAP_PROP_FPS,          CAMERA_FPS)

        self.width  = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.height = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        print(f"[OK]  Camera opened  {self.width} x {self.height}")
        return True

    def read(self):
        """
        Read one frame.
        Frame is flipped horizontally — natural mirror interaction.
        Returns (True, frame) or (False, None).
        """
        if self._cap is None:
            return False, None

        ret, frame = self._cap.read()

        # Single reconnect attempt on drop
        if not ret:
            self._cap.release()
            self._cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)
            ret, frame = self._cap.read()

        if ret:
            frame = cv2.flip(frame, 1)

        return ret, frame

    def release(self):
        """Release webcam and close all OpenCV windows."""
        if self._cap is not None:
            self._cap.release()
        cv2.destroyAllWindows()