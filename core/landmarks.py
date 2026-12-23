"""
PhysioLens — Facial Landmark Indices
======================================
MediaPipe Face Mesh places 468 three-dimensional landmarks
across the face. These constants define each Region of Interest (ROI).

All indices validated against the MediaPipe canonical face model.
Corrected v2 — cheek ROIs now sit on the lateral cheek,
away from the nose bridge (bug present in earlier single-file builds).

Anatomical note
---------------
  LEFT  cheek (anatomical) appears on the RIGHT in the mirrored view.
  RIGHT cheek (anatomical) appears on the LEFT  in the mirrored view.
"""

# Forehead — central strip between hairline and eyebrows.
# Highest rPPG signal quality: thin skin, dense capillaries,
# least affected by expression movement.
FOREHEAD = [
    10, 151, 9, 8, 107, 55, 65, 52, 53, 63,
    105, 66, 69, 104, 108, 336, 285, 295, 282,
    283, 293, 334, 296, 338, 337
]

# Left cheek (anatomical) — lateral region, away from nose.
# Appears on the RIGHT side of the mirrored webcam display.
LEFT_CHEEK = [
    50, 101, 118, 117, 116, 123, 147,
    213, 192, 214, 210, 169, 135, 138
]

# Right cheek (anatomical) — lateral region, away from nose.
# Appears on the LEFT side of the mirrored webcam display.
RIGHT_CHEEK = [
    280, 330, 347, 346, 345, 352, 376,
    433, 416, 434, 430, 394, 364, 367
]

# Eye landmarks for EAR computation.
# Order: [left_corner, upper_left, upper_right,
#         right_corner, lower_right, lower_left]
LEFT_EYE  = [362, 385, 387, 263, 373, 380]
RIGHT_EYE = [33,  160, 158, 133, 153, 144]