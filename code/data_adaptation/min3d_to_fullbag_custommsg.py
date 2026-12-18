#!/usr/bin/env python3
"""Convert a raw MIN3D underground sequence into a ROS bag for FAST-LIVO2 (thesis Appendix 1).

Input : RGB PNGs, Livox .ply clouds, IMU CSV and calibration.yaml of one MIN3D sequence.
Output: <sequence>/und1_full_custommsg_filtered.bag with /camera/image_raw, /camera/camera_info,
        /livox/imu and /livox/lidar (livox_ros_driver/CustomMsg).
RGB timestamps are shifted so the first image aligns with the first LiDAR frame; points outside
0.5-60 m or with non-finite coordinates are dropped; only the first TEST_DURATION seconds are written.

Requires ROS Noetic (rosbag, cv_bridge), livox_ros_driver and plyfile.
Usage: python min3d_to_fullbag_custommsg.py [path/to/und1]
"""
import csv
import glob
import sys
from pathlib import Path

import cv2
import numpy as np
import rosbag
import rospy
import yaml
from cv_bridge import CvBridge
from plyfile import PlyData
from sensor_msgs.msg import Image, Imu, CameraInfo
from std_msgs.msg import Header
from livox_ros_driver.msg import CustomMsg, CustomPoint
from tqdm import tqdm


ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("und1")
CALIB_PATH = ROOT / "calibration.yaml"
IMU_CSV = ROOT / "und_1_imu_livox.csv"
OUT_BAG = ROOT / "und1_full_custommsg_filtered.bag"


TEST_DURATION = 600.0

TOPIC_IMAGE = "/camera/image_raw"
TOPIC_CAMERA_INFO = "/camera/camera_info"
TOPIC_IMU = "/livox/imu"
TOPIC_LIDAR = "/livox/lidar"

FRAME_CAMERA = "camera"
FRAME_IMU = "livox_imu"
FRAME_LIDAR = "livox"

MIN_RANGE = 0.5
MAX_RANGE = 60.0


def find_rgb_dir(root: Path) -> Path:
    cands = [
        root / "rgb" / "RGB",
        root / "rgb",
    ]
    for c in cands:
        if c.exists():
            pngs = list(c.rglob("*.png"))
            if pngs:
                return c
    raise FileNotFoundError("RGB .png directory not found")


def find_lidar_dir(root: Path) -> Path:
    cands = [
        root / "lidar" / "Livox",
        root / "lidar",
    ]
    for c in cands:
        if c.exists():
            plys = list(c.rglob("*.ply"))
            if plys:
                return c
    raise FileNotFoundError("Livox .ply directory not found")


def ts_from_name(path: Path) -> float:
    return float(path.stem)


def load_camera_info(calib_path: Path) -> CameraInfo:
    with open(calib_path, "r") as f:
        calib = yaml.safe_load(f)

    cam = calib["rgb_rs"]
    fx, fy, cx, cy = cam["intrinsics"]
    width, height = cam["resolution"]
    D = cam["distortion_coeffs"]

    msg = CameraInfo()
    msg.width = width
    msg.height = height
    msg.distortion_model = "plumb_bob"
    msg.D = D
    msg.K = [
        fx, 0.0, cx,
        0.0, fy, cy,
        0.0, 0.0, 1.0
    ]
    msg.R = [
        1.0, 0.0, 0.0,
        0.0, 1.0, 0.0,
        0.0, 0.0, 1.0
    ]
    msg.P = [
        fx, 0.0, cx, 0.0,
        0.0, fy, cy, 0.0,
        0.0, 0.0, 1.0, 0.0
    ]
    msg.header.frame_id = FRAME_CAMERA
    return msg


def inspect_offset_time_unit(offset_time: np.ndarray) -> str:
    mx = float(np.max(offset_time)) if len(offset_time) > 0 else 0.0
    if mx < 1e3:
        return "seconds"
    return "microseconds"


def read_ply_custom_points(ply_path: Path):
    ply = PlyData.read(str(ply_path))
    data = ply["cloud"].data

    x = np.asarray(data["x"], dtype=np.float32)
    y = np.asarray(data["y"], dtype=np.float32)
    z = np.asarray(data["z"], dtype=np.float32)

    reflectivity = np.asarray(data["reflectivity"])
    tag = np.asarray(data["tag"])
    line = np.asarray(data["line"])
    offset_time = np.asarray(data["offset_time"])

    dist = np.sqrt(x * x + y * y + z * z)
    mask = (dist > MIN_RANGE) & (dist < MAX_RANGE)

    x = x[mask]
    y = y[mask]
    z = z[mask]
    reflectivity = reflectivity[mask]
    tag = tag[mask]
    line = line[mask]
    offset_time = offset_time[mask]

    finite_mask = np.isfinite(x) & np.isfinite(y) & np.isfinite(z)
    x = x[finite_mask]
    y = y[finite_mask]
    z = z[finite_mask]
    reflectivity = reflectivity[finite_mask]
    tag = tag[finite_mask]
    line = line[finite_mask]
    offset_time = offset_time[finite_mask]

    reflectivity = np.clip(np.round(reflectivity), 0, 255).astype(np.uint8)
    tag = np.clip(np.round(tag), 0, 255).astype(np.uint8)
    line = np.clip(np.round(line), 0, 255).astype(np.uint8)

    unit = inspect_offset_time_unit(offset_time)
    if unit == "seconds":
        offset_time = np.round(offset_time * 1e6)
    else:
        offset_time = np.round(offset_time)

    offset_time = np.clip(offset_time, 0, np.iinfo(np.uint32).max).astype(np.uint32)

    return x, y, z, reflectivity, tag, line, offset_time, unit


def make_custommsg(stamp: float, x, y, z, reflectivity, tag, line, offset_time) -> CustomMsg:
    msg = CustomMsg()
    msg.header = Header()
    msg.header.stamp = rospy.Time.from_sec(stamp)
    msg.header.frame_id = FRAME_LIDAR

    msg.timebase = int(stamp * 1e9)
    msg.point_num = len(x)
    msg.lidar_id = 0
    msg.rsvd = [0, 0, 0]

    pts = []
    for i in range(len(x)):
        p = CustomPoint()
        p.offset_time = int(offset_time[i])
        p.x = float(x[i])
        p.y = float(y[i])
        p.z = float(z[i])
        p.reflectivity = int(reflectivity[i])
        p.tag = int(tag[i])
        p.line = int(line[i])
        pts.append(p)

    msg.points = pts
    return msg


def main():
    rospy.rostime.set_rostime_initialized(True)
    bridge = CvBridge()

    rgb_dir = find_rgb_dir(ROOT)
    lidar_dir = find_lidar_dir(ROOT)

    rgb_files = sorted(
        [Path(p) for p in glob.glob(str(rgb_dir / "**/*.png"), recursive=True)],
        key=ts_from_name
    )
    lidar_files = sorted(
        [Path(p) for p in glob.glob(str(lidar_dir / "**/*.ply"), recursive=True)],
        key=ts_from_name
    )

    if not rgb_files or not lidar_files:
        raise RuntimeError("No RGB or LiDAR files found")

    with open(IMU_CSV, "r") as f:
        imu_total = sum(1 for _ in f) - 1

    rgb_t0 = ts_from_name(rgb_files[0])
    lid_t0 = ts_from_name(lidar_files[0])

    rgb_shift = lid_t0 - rgb_t0

    t_start = lid_t0
    t_end = lid_t0 + TEST_DURATION

    cam_info = load_camera_info(CALIB_PATH)

    num_img = 0
    num_imu = 0
    num_lidar = 0
    first_lidar_unit = None

    with rosbag.Bag(str(OUT_BAG), "w") as bag:
        for img_path in tqdm(rgb_files, desc="RGB", ncols=100):
            t_rgb_raw = ts_from_name(img_path)
            t_rgb = t_rgb_raw + rgb_shift
            if t_rgb < t_start or t_rgb > t_end:
                continue

            img = cv2.imread(str(img_path), cv2.IMREAD_COLOR)
            if img is None:
                continue

            img_msg: Image = bridge.cv2_to_imgmsg(img, encoding="bgr8")
            img_msg.header.stamp = rospy.Time.from_sec(t_rgb)
            img_msg.header.frame_id = FRAME_CAMERA

            cam_info_msg = CameraInfo()
            cam_info_msg.header.stamp = rospy.Time.from_sec(t_rgb)
            cam_info_msg.header.frame_id = FRAME_CAMERA
            cam_info_msg.width = cam_info.width
            cam_info_msg.height = cam_info.height
            cam_info_msg.distortion_model = cam_info.distortion_model
            cam_info_msg.D = list(cam_info.D)
            cam_info_msg.K = list(cam_info.K)
            cam_info_msg.R = list(cam_info.R)
            cam_info_msg.P = list(cam_info.P)

            bag.write(TOPIC_IMAGE, img_msg, img_msg.header.stamp)
            bag.write(TOPIC_CAMERA_INFO, cam_info_msg, cam_info_msg.header.stamp)
            num_img += 1

        with open(IMU_CSV, "r") as f:
            reader = csv.DictReader(f, skipinitialspace=True)
            for row in tqdm(reader, total=imu_total, desc="IMU", ncols=100):
                t = float(row["timestamp"])
                if t < t_start or t > t_end:
                    continue

                msg = Imu()
                msg.header.stamp = rospy.Time.from_sec(t)
                msg.header.frame_id = FRAME_IMU

                msg.linear_acceleration.x = float(row["linear_acceleration_x"])
                msg.linear_acceleration.y = float(row["linear_acceleration_y"])
                msg.linear_acceleration.z = float(row["linear_acceleration_z"])

                msg.angular_velocity.x = float(row["angular_velocity_x"])
                msg.angular_velocity.y = float(row["angular_velocity_y"])
                msg.angular_velocity.z = float(row["angular_velocity_z"])

                msg.orientation_covariance[0] = -1.0

                bag.write(TOPIC_IMU, msg, msg.header.stamp)
                num_imu += 1

        for ply_path in tqdm(lidar_files, desc="LiDAR", ncols=100):
            t = ts_from_name(ply_path)
            if t < t_start or t > t_end:
                continue

            x, y, z, reflectivity, tag, line, offset_time, unit = read_ply_custom_points(ply_path)
            if first_lidar_unit is None:
                first_lidar_unit = unit

            if num_lidar < 5:
                tqdm.write(f"[DEBUG] {ply_path.name}: kept {len(x)} points after range filtering")

            livox_msg = make_custommsg(t, x, y, z, reflectivity, tag, line, offset_time)
            bag.write(TOPIC_LIDAR, livox_msg, livox_msg.header.stamp)
            num_lidar += 1

    tqdm.write("Done.")
    tqdm.write(f"bag: {OUT_BAG}")
    tqdm.write(f"RGB written: {num_img}")
    tqdm.write(f"IMU written: {num_imu}")
    tqdm.write(f"LiDAR written: {num_lidar}")
    tqdm.write(f"time range: {t_start} -> {t_end}")
    tqdm.write(f"rgb_shift: {rgb_shift}")
    tqdm.write(f"first_lidar_offset_time_unit_guess: {first_lidar_unit}")
    tqdm.write(f"range_filter: [{MIN_RANGE}, {MAX_RANGE}] m")


if __name__ == "__main__":
    main()
