"""Detect pose jumps between neighbouring frames in COLMAP images.txt (thesis Section 5.2.2).

For world-to-camera poses the camera centre is C = -R^T t. For each pair of consecutive frames
the script computes the centre displacement d and the relative rotation angle theta, and flags
candidates above a robust threshold: min(median + 5 * 1.4826 * MAD, 99.5% quantile).
The strong-jump rules that decide removal are applied in create_clean_img_pose_colmap.py.

Input : <GSSDF_DATA>/<SCENE>_colmap/sparse/0/images.txt
Output: <GSSDF_DATA>/<SCENE>_pose_step_stats.csv, <GSSDF_DATA>/<SCENE>_pose_anomalies.csv
"""

import os
import numpy as np
import pandas as pd


# =========================
# 1. Paths
# =========================

# Set GSSDF_DATA to the GS-SDF data folder and SCENE to the sequence name, e.g.
#   GSSDF_DATA=/path/to/GS-SDF/data SCENE=cave01 python <script>.py
DATA_DIR = os.environ.get("GSSDF_DATA", "data")
SCENE = os.environ.get("SCENE", "cave01")

images_txt = os.path.join(DATA_DIR, f"{SCENE}_colmap/sparse/0/images.txt")

output_pose_steps_csv = os.path.join(DATA_DIR, f"{SCENE}_pose_step_stats.csv")
output_anomaly_csv = os.path.join(DATA_DIR, f"{SCENE}_pose_anomalies.csv")


# =========================
# 2. Quaternion to rotation matrix
# =========================

def qvec_to_rotmat(qvec):
    """
    Quaternion order in COLMAP images.txt:
    qw qx qy qz
    """
    qw, qx, qy, qz = qvec

    # Normalise to avoid numerical error
    norm = np.linalg.norm(qvec)
    if norm == 0:
        return np.eye(3)

    qw, qx, qy, qz = qvec / norm

    R = np.array([
        [
            1 - 2 * qy * qy - 2 * qz * qz,
            2 * qx * qy - 2 * qz * qw,
            2 * qx * qz + 2 * qy * qw
        ],
        [
            2 * qx * qy + 2 * qz * qw,
            1 - 2 * qx * qx - 2 * qz * qz,
            2 * qy * qz - 2 * qx * qw
        ],
        [
            2 * qx * qz - 2 * qy * qw,
            2 * qy * qz + 2 * qx * qw,
            1 - 2 * qx * qx - 2 * qy * qy
        ]
    ])

    return R


def rotation_angle_deg(R1, R2):
    """
    Relative rotation angle between two rotation matrices, in degrees
    """
    R_rel = R1.T @ R2
    cos_theta = (np.trace(R_rel) - 1.0) / 2.0
    cos_theta = np.clip(cos_theta, -1.0, 1.0)
    theta = np.arccos(cos_theta)
    return np.degrees(theta)


# =========================
# 3. Read images.txt
# =========================

def read_colmap_images_txt(path):
    records = []

    with open(path, "r") as f:
        lines = f.readlines()

    i = 0

    while i < len(lines):
        line = lines[i].strip()

        if line == "" or line.startswith("#"):
            i += 1
            continue

        parts = line.split()

        # IMAGE_ID, QW, QX, QY, QZ, TX, TY, TZ, CAMERA_ID, NAME
        if len(parts) >= 10:
            image_id = int(parts[0])
            qvec = np.array([float(parts[1]), float(parts[2]), float(parts[3]), float(parts[4])])
            tvec = np.array([float(parts[5]), float(parts[6]), float(parts[7])])
            camera_id = int(parts[8])
            image_name = parts[9]

            frame_id = int(os.path.splitext(image_name)[0])

            R = qvec_to_rotmat(qvec)

            # images.txt stores world-to-camera poses: X_cam = R * X_world + t
            # Camera centre C = -R^T * t
            center = -R.T @ tvec

            records.append({
                "image_id": image_id,
                "image_name": image_name,
                "frame_id": frame_id,
                "camera_id": camera_id,
                "qw": qvec[0],
                "qx": qvec[1],
                "qy": qvec[2],
                "qz": qvec[3],
                "tx": tvec[0],
                "ty": tvec[1],
                "tz": tvec[2],
                "cx": center[0],
                "cy": center[1],
                "cz": center[2],
                "R": R
            })

            # Each COLMAP image line is followed by a POINTS2D line; skip it
            i += 2
        else:
            i += 1

    df = pd.DataFrame(records)

    # Restore temporal order by frame number
    df = df.sort_values(by="frame_id").reset_index(drop=True)

    return df


# =========================
# 4. Robust anomaly threshold
# =========================

def robust_threshold(values, k=5.0):
    """
    Use median + k * MAD as the anomaly threshold.
    MAD = median(|x - median(x)|)
    """
    values = np.asarray(values)

    median = np.median(values)
    mad = np.median(np.abs(values - median))

    # Avoid MAD = 0
    if mad == 0:
        threshold = np.percentile(values, 99)
    else:
        threshold = median + k * 1.4826 * mad

    return median, mad, threshold


# =========================
# 5. Main
# =========================

def main():
    df = read_colmap_images_txt(images_txt)

    print(f"Loaded images: {len(df)}")

    step_records = []

    for i in range(1, len(df)):
        prev = df.iloc[i - 1]
        curr = df.iloc[i]

        c_prev = np.array([prev["cx"], prev["cy"], prev["cz"]])
        c_curr = np.array([curr["cx"], curr["cy"], curr["cz"]])

        trans_step = np.linalg.norm(c_curr - c_prev)

        R_prev = prev["R"]
        R_curr = curr["R"]

        rot_step_deg = rotation_angle_deg(R_prev, R_curr)

        frame_gap = int(curr["frame_id"] - prev["frame_id"])

        step_records.append({
            "prev_image_name": prev["image_name"],
            "curr_image_name": curr["image_name"],
            "prev_frame_id": int(prev["frame_id"]),
            "curr_frame_id": int(curr["frame_id"]),
            "frame_gap": frame_gap,
            "trans_step": trans_step,
            "rot_step_deg": rot_step_deg,
            "curr_cx": curr["cx"],
            "curr_cy": curr["cy"],
            "curr_cz": curr["cz"]
        })

    step_df = pd.DataFrame(step_records)

    # Robust thresholds
    trans_median, trans_mad, trans_threshold = robust_threshold(step_df["trans_step"], k=5.0)
    rot_median, rot_mad, rot_threshold = robust_threshold(step_df["rot_step_deg"], k=5.0)

    # Also use the 99.5% quantile so the threshold is not too loose
    trans_q995 = step_df["trans_step"].quantile(0.995)
    rot_q995 = step_df["rot_step_deg"].quantile(0.995)

    final_trans_threshold = min(trans_threshold, trans_q995)
    final_rot_threshold = min(rot_threshold, rot_q995)

    step_df["trans_anomaly"] = step_df["trans_step"] > final_trans_threshold
    step_df["rot_anomaly"] = step_df["rot_step_deg"] > final_rot_threshold
    step_df["pose_anomaly"] = step_df["trans_anomaly"] | step_df["rot_anomaly"]

    anomaly_df = step_df[step_df["pose_anomaly"]].copy()

    # Save results
    step_df.drop(columns=[]).to_csv(output_pose_steps_csv, index=False)
    anomaly_df.to_csv(output_anomaly_csv, index=False)

    print("\nTranslation step statistics:")
    print(f"Median: {trans_median:.6f} m")
    print(f"MAD: {trans_mad:.6f}")
    print(f"Threshold by MAD: {trans_threshold:.6f} m")
    print(f"99.5% quantile: {trans_q995:.6f} m")
    print(f"Final threshold: {final_trans_threshold:.6f} m")

    print("\nRotation step statistics:")
    print(f"Median: {rot_median:.6f} deg")
    print(f"MAD: {rot_mad:.6f}")
    print(f"Threshold by MAD: {rot_threshold:.6f} deg")
    print(f"99.5% quantile: {rot_q995:.6f} deg")
    print(f"Final threshold: {final_rot_threshold:.6f} deg")

    print("\nAnomaly result:")
    print(f"Total pose steps: {len(step_df)}")
    print(f"Pose anomalies: {len(anomaly_df)}")
    print(f"Saved all pose step stats to: {output_pose_steps_csv}")
    print(f"Saved pose anomalies to: {output_anomaly_csv}")

    if len(anomaly_df) > 0:
        print("\nTop anomaly frames:")
        print(anomaly_df[[
            "prev_image_name",
            "curr_image_name",
            "prev_frame_id",
            "curr_frame_id",
            "frame_gap",
            "trans_step",
            "rot_step_deg",
            "trans_anomaly",
            "rot_anomaly"
        ]].sort_values(
            by=["trans_step", "rot_step_deg"],
            ascending=False
        ).head(20))
    else:
        print("\nNo obvious pose anomalies detected.")


if __name__ == "__main__":
    main()
