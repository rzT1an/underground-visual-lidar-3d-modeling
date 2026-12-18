"""Remap SuperLoc MEI omnidirectional images to a virtual pinhole camera (thesis Appendix 1).

Builds a fixed map with cv2.omnidir.initUndistortRectifyMap (needs opencv-contrib) and applies
cv2.remap to every frame of /camera_1/image_raw. Writes /camera_1/image_pinhole (640 x 480,
zero distortion) to <name>_pinhole_remap.bag, copies all other topics unchanged, and saves
raw/rectified previews of the first, middle and last frame for a visual check.

Usage: SUPERLOC_SEQ_DIR=/path/to/cave01 python superloc_convert_mei_remap.py
       (expects /path/to/cave01/cave01.bag)
"""

import os
import rosbag
import cv2
import numpy as np
from cv_bridge import CvBridge
from tqdm import tqdm

if not hasattr(cv2, 'omnidir'):
    raise ImportError("cv2.omnidir not found; please install opencv-contrib-python.")

print("OpenCV version:", cv2.__version__)

# =========================
# 1. Original MEI camera parameters
# =========================
xi_cv = np.array([[1.583106303248484]], dtype=np.float64)

K_mei = np.array([
    [758.31532578, 0.0, 318.27111165],
    [0.0, 676.64922128, 239.79816832],
    [0.0, 0.0, 1.0]
], dtype=np.float64)

D_cv = np.array([
    [-0.05909822, 0.17934774, 0.00168195, -0.00058880]
], dtype=np.float64)

# =========================
# 2. Target pinhole model parameters
# =========================
width = 640
height = 480

# Virtual pinhole focal length (thesis Appendix 1: fx = fy = 450, cx = 320, cy = 240).
# Keep it identical in the FAST-LIVO2 camera config, the COLMAP conversion and the GS-SDF config.
FOCAL = 450.0

K_pinhole = np.array([
    [FOCAL, 0.0, 320.0],
    [0.0, FOCAL, 240.0],
    [0.0, 0.0, 1.0]
], dtype=np.float64)

R = np.eye(3, dtype=np.float64)

# =========================
# 3. Input/output paths and topics
# =========================
SEQ_DIR = os.environ.get("SUPERLOC_SEQ_DIR", "cave01")
SEQ = os.path.basename(os.path.normpath(SEQ_DIR))
in_bag_path = os.path.join(SEQ_DIR, f"{SEQ}.bag")
out_bag_path = os.path.join(SEQ_DIR, f"{SEQ}_pinhole_remap.bag")

image_in_topic = '/camera_1/image_raw'
image_out_topic = '/camera_1/image_pinhole'

preview_dir = os.path.join(SEQ_DIR, "remap_preview")
os.makedirs(preview_dir, exist_ok=True)

bridge = CvBridge()

# =========================
# 4. Count image frames first
# =========================
print("Counting image frames ...")
num_img_total = 0
with rosbag.Bag(in_bag_path, 'r') as bag_count:
    for topic, msg, t in bag_count.read_messages(topics=[image_in_topic]):
        num_img_total += 1

if num_img_total == 0:
    raise RuntimeError(f"No image frames found on {image_in_topic}.")

mid_idx = num_img_total // 2
last_idx = num_img_total - 1

target_indices = {0, mid_idx, last_idx}

print(f"Total image frames: {num_img_total}")
print(f"Exporting previews of frames 0, {mid_idx} and {last_idx}")

# =========================
# 5. Build remapping tables
# =========================
print("Building undistort/rectify maps ...")
map1, map2 = cv2.omnidir.initUndistortRectifyMap(
    K_mei,
    D_cv,
    xi_cv,
    R,
    K_pinhole,
    (width, height),
    cv2.CV_32FC1,
    cv2.omnidir.RECTIFY_PERSPECTIVE
)

print("Maps ready, converting bag ...")

# =========================
# 6. Convert the bag and save preview frames
# =========================
if not os.path.exists(in_bag_path):
    raise FileNotFoundError(f"Input bag not found: {in_bag_path}")

in_bag = rosbag.Bag(in_bag_path, 'r')
total_msgs = in_bag.get_message_count()

img_idx = 0

with rosbag.Bag(out_bag_path, 'w') as outbag:
    for topic, msg, t in tqdm(in_bag.read_messages(), total=total_msgs):
        if topic == image_in_topic:
            cv_img = bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')

            rect = cv2.remap(
                cv_img,
                map1,
                map2,
                interpolation=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_CONSTANT
            )

            if img_idx in target_indices:
                raw_path = os.path.join(preview_dir, f'raw_{img_idx:05d}.png')
                rect_path = os.path.join(preview_dir, f'rect_{img_idx:05d}.png')
                cv2.imwrite(raw_path, cv_img)
                cv2.imwrite(rect_path, rect)

            new_msg = bridge.cv2_to_imgmsg(rect, encoding='bgr8')
            new_msg.header = msg.header
            outbag.write(image_out_topic, new_msg, t)

            img_idx += 1
        else:
            outbag.write(topic, msg, t)

in_bag.close()

print("\nConversion finished.")
print(f"Input bag: {in_bag_path}")
print(f"Output bag: {out_bag_path}")
print(f"Input image topic: {image_in_topic}")
print(f"Output image topic: {image_out_topic}")
print(f"Converted image frames: {img_idx}")

print("\nPreview directory:")
print(f"  {preview_dir}")
print("Contains:")
print(f"  raw_{0:05d}.png / rect_{0:05d}.png")
print(f"  raw_{mid_idx:05d}.png / rect_{mid_idx:05d}.png")
print(f"  raw_{last_idx:05d}.png / rect_{last_idx:05d}.png")

print("\nUse these values in FAST-LIVO2 / GS-SDF / rosbag_to_colmap.py:")
print(f"  fx = {K_pinhole[0, 0]}")
print(f"  fy = {K_pinhole[1, 1]}")
print(f"  cx = {K_pinhole[0, 2]}")
print(f"  cy = {K_pinhole[1, 2]}")
print("  width = 640")
print("  height = 480")
print("  k1 = 0, k2 = 0, p1 = 0, p2 = 0")
