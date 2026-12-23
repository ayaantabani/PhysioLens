"""
PhysioLens — Multi-Face Tracker
==================================
Exhibition mode support: keeps one BiometricState per person in
frame (up to MAX_FACES) and matches faces across frames by
nose-tip proximity, so each person's buffers, calibration and
labels stay separate. Simultaneous multi-person measurement from
one webcam was demonstrated by Poh, McDuff & Picard (2010).
"""

import numpy as np

from core.biometrics import BiometricState

_MATCH_DIST = 0.12   # normalised nose-tip distance for "same person"


class TrackedFace:
    def __init__(self, face_id: int, nose_xy):
        self.face_id = face_id
        self.state = BiometricState()
        self.nose_xy = nose_xy
        self.landmarks = None
        self.missed = 0


class FaceTracker:
    def __init__(self, max_faces: int = 3):
        self.max_faces = max_faces
        self.faces = {}          # face_id -> TrackedFace
        self._next_id = 1

    def update(self, face_landmarks_list, w: int, h: int):
        """
        Match this frame's faces to tracked faces. Each entry of
        face_landmarks_list is a MediaPipe landmark list. Returns
        the list of TrackedFace objects seen this frame.
        """
        detections = []
        for lms in (face_landmarks_list or []):
            nose = lms.landmark[1]
            detections.append(((nose.x, nose.y), lms))

        seen = []
        used = set()
        for nose_xy, lms in detections:
            best_id, best_d = None, _MATCH_DIST
            for fid, tf in self.faces.items():
                if fid in used:
                    continue
                d = float(np.hypot(nose_xy[0] - tf.nose_xy[0],
                                   nose_xy[1] - tf.nose_xy[1]))
                if d < best_d:
                    best_id, best_d = fid, d
            if best_id is None:
                if len(self.faces) >= self.max_faces:
                    continue
                best_id = self._next_id
                self._next_id += 1
                self.faces[best_id] = TrackedFace(best_id, nose_xy)
            tf = self.faces[best_id]
            tf.nose_xy = nose_xy
            tf.landmarks = lms
            tf.missed = 0
            used.add(best_id)
            seen.append(tf)

        # Age out faces that left the frame (~1 s at 30 fps)
        for fid in list(self.faces):
            if fid not in used:
                self.faces[fid].missed += 1
                if self.faces[fid].missed > 30:
                    del self.faces[fid]
        return seen
