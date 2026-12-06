"""Draws the UML stick-figure actor used by usecase.dot (actor.png). Needs only OpenCV + NumPy."""
import sys

import cv2
import numpy as np

W, H = 120, 200
img = np.full((H, W, 4), 0, np.uint8)
c = (0, 0, 0, 255)
cv2.circle(img, (60, 30), 22, c, 4, cv2.LINE_AA)
cv2.line(img, (60, 52), (60, 120), c, 4, cv2.LINE_AA)
cv2.line(img, (18, 78), (102, 78), c, 4, cv2.LINE_AA)
cv2.line(img, (60, 120), (22, 190), c, 4, cv2.LINE_AA)
cv2.line(img, (60, 120), (98, 190), c, 4, cv2.LINE_AA)
cv2.imwrite(sys.argv[1] if len(sys.argv) > 1 else "actor.png", img)
