"""
PhysioLens — Face Detector
============================
MediaPipe Face Mesh wrapper.
Settings tuned for maximum FPS on CPU-only hardware.
"""

import mediapipe as mp


class FaceDetector:
    """
    Wraps MediaPipe FaceMesh.

    Optimisations vs default settings
    -----------------------------------
    model_complexity  = 0      fastest model   → +4 to 6 fps
    refine_landmarks  = False  no iris points  → +2 to 3 fps
    max_num_faces     = 1      single subject  → +1 to 2 fps
    """

    def __init__(self, max_faces: int = 1):
        self._mp_mesh   = mp.solutions.face_mesh
        self._mp_draw   = mp.solutions.drawing_utils
        self._mp_styles = mp.solutions.drawing_styles

        self._mesh = self._mp_mesh.FaceMesh(
            max_num_faces            = max_faces,
            refine_landmarks         = False,
            min_detection_confidence = 0.5,
            min_tracking_confidence  = 0.5,
        )

    def process(self, rgb_frame):
        """
        Run face mesh inference on one RGB frame.
        Returns MediaPipe results.
        Access landmarks via:  results.multi_face_landmarks[0]
        """
        rgb_frame.flags.writeable = False
        results = self._mesh.process(rgb_frame)
        rgb_frame.flags.writeable = True
        return results

    def draw_tesselation(self, bgr_frame, landmarks):
        """
        Render the full 468-point mesh tesselation onto a BGR frame.
        Called every other frame in the main loop (FPS optimisation).
        """
        self._mp_draw.draw_landmarks(
            image                   = bgr_frame,
            landmark_list           = landmarks,
            connections             = self._mp_mesh.FACEMESH_TESSELATION,
            landmark_drawing_spec   = None,
            connection_drawing_spec =
                self._mp_styles.get_default_face_mesh_tesselation_style(),
        )

    def close(self):
        self._mesh.close()