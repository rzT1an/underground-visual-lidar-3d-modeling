"""Build a filtered GS-SDF dataset without image outliers and pose jumps (thesis Section 5.3).

A frame is removed if
  - Q < 0.15 or N_bright < 0.05 (image outlier), or
  - it is a pose candidate from pose_anomaly_check.py with d > 1.5 m,
    or d > 1.0 m and theta > 20 deg, or theta > 35 deg (strong pose jump).
At most 3% of all frames are removed (priority: image+pose, then pose, then image).
All depth files are kept; images/ and sparse/0/images.txt are filtered consistently.

Run quality_scoring_only.py and pose_anomaly_check.py first.
Input : <SCENE>_colmap/, <SCENE>_quality_scores_ordered.csv, <SCENE>_pose_anomalies.csv
Output: <SCENE>_colmap_clean_img_pose/  (an existing folder is deleted and recreated),
        <SCENE>_removed_img_pose.csv, <SCENE>_kept_clean_img_pose.txt
"""

import os
import shutil
import pandas as pd
from tqdm import tqdm

# =========================
# 1. Paths
# =========================

# Set GSSDF_DATA to the GS-SDF data folder and SCENE to the sequence name, e.g.
#   GSSDF_DATA=/path/to/GS-SDF/data SCENE=cave01 python <script>.py
DATA_DIR = os.environ.get("GSSDF_DATA", "data")
SCENE = os.environ.get("SCENE", "cave01")

src_dir = os.path.join(DATA_DIR, f"{SCENE}_colmap")
dst_dir = os.path.join(DATA_DIR, f"{SCENE}_colmap_clean_img_pose")

quality_csv = os.path.join(DATA_DIR, f"{SCENE}_quality_scores_ordered.csv")
pose_anomaly_csv = os.path.join(DATA_DIR, f"{SCENE}_pose_anomalies.csv")

removed_csv = os.path.join(DATA_DIR, f"{SCENE}_removed_img_pose.csv")
kept_txt = os.path.join(DATA_DIR, f"{SCENE}_kept_clean_img_pose.txt")

src_images_dir = os.path.join(src_dir, "images")
src_depths_dir = os.path.join(src_dir, "depths")
src_sparse_dir = os.path.join(src_dir, "sparse", "0")

dst_images_dir = os.path.join(dst_dir, "images")
dst_depths_dir = os.path.join(dst_dir, "depths")
dst_sparse_dir = os.path.join(dst_dir, "sparse", "0")


# =========================
# 2. Image outlier criteria
# =========================

quality_threshold = 0.15
brightness_threshold = 0.05


# =========================
# 3. Strong pose-jump criteria
# =========================
# Remove only obvious jumps, not every entry in pose_anomalies

strong_trans_threshold = 1.5
medium_trans_threshold = 1.0
medium_rot_threshold = 20.0
strong_rot_threshold = 35.0

# Remove at most 3% of all images to preserve view coverage
max_remove_ratio = 0.03


# =========================
# 4. Load image-quality outliers
# =========================

quality_df = pd.read_csv(quality_csv)

img_bad_mask = (
    (quality_df["quality_score"] < quality_threshold) |
    (quality_df["brightness_norm"] < brightness_threshold)
)

img_bad_df = quality_df[img_bad_mask].copy()
img_bad_names = set(img_bad_df["image_name"].tolist())

print("Image bad-frame candidates:")
print(f"Image bad frames: {len(img_bad_names)}")


# =========================
# 5. Load strong pose anomalies
# =========================

pose_df = pd.read_csv(pose_anomaly_csv)

pose_strong_mask = (
    (pose_df["trans_step"] > strong_trans_threshold) |
    (
        (pose_df["trans_step"] > medium_trans_threshold) &
        (pose_df["rot_step_deg"] > medium_rot_threshold)
    ) |
    (pose_df["rot_step_deg"] > strong_rot_threshold)
)

pose_bad_df = pose_df[pose_strong_mask].copy()

# For a jump between neighbours, remove curr_image_name
pose_bad_names = set(pose_bad_df["curr_image_name"].tolist())

print("\nPose strong anomaly candidates:")
print(f"All pose anomalies: {len(pose_df)}")
print(f"Strong pose anomalies selected: {len(pose_bad_names)}")

print("\nTop selected pose anomalies:")
if len(pose_bad_df) > 0:
    print(pose_bad_df[[
        "prev_image_name",
        "curr_image_name",
        "trans_step",
        "rot_step_deg",
        "trans_anomaly",
        "rot_anomaly"
    ]].sort_values(
        by=["trans_step", "rot_step_deg"],
        ascending=False
    ).head(20))


# =========================
# 6. Merge removal lists and cap the removal ratio
# =========================

remove_names = img_bad_names | pose_bad_names

remove_df = quality_df[quality_df["image_name"].isin(remove_names)].copy()
remove_df["remove_reason"] = remove_df["image_name"].apply(
    lambda name: (
        "image+pose" if name in img_bad_names and name in pose_bad_names
        else "image" if name in img_bad_names
        else "pose"
    )
)

max_remove_num = int(len(quality_df) * max_remove_ratio)

if len(remove_df) > max_remove_num:
    print(f"\nWarning: remove candidates exceed max_remove_ratio.")
    print(f"Limit removal to {max_remove_num} frames.")

    # Removal priority: image+pose outliers, then pose outliers, then image outliers
    def priority(row):
        if row["remove_reason"] == "image+pose":
            return 0
        if row["remove_reason"] == "pose":
            return 1
        return 2

    remove_df["priority"] = remove_df.apply(priority, axis=1)
    remove_df = remove_df.sort_values(
        by=["priority", "quality_score"],
        ascending=[True, True]
    ).head(max_remove_num)

remove_names = set(remove_df["image_name"].tolist())

kept_df = quality_df[~quality_df["image_name"].isin(remove_names)].copy()
kept_names = set(kept_df["image_name"].tolist())

print("\nFinal removal setting:")
print(f"Total images: {len(quality_df)}")
print(f"Removed images: {len(remove_df)}")
print(f"Kept images: {len(kept_df)}")
print(f"Remove ratio: {len(remove_df) / len(quality_df) * 100:.2f}%")

print("\nRemoved frame summary:")
print(remove_df[[
    "image_name",
    "frame_id",
    "quality_score",
    "brightness_norm",
    "sharpness_norm",
    "contrast_norm",
    "remove_reason"
]].head(30))

remove_df.to_csv(removed_csv, index=False)
kept_df["image_path"].to_csv(kept_txt, index=False, header=False)

print(f"\nSaved removed frames to: {removed_csv}")
print(f"Saved kept frames to: {kept_txt}")


# =========================
# 7. Create output directories
# =========================

if os.path.exists(dst_dir):
    print(f"\nWarning: {dst_dir} already exists. It will be removed.")
    shutil.rmtree(dst_dir)

os.makedirs(dst_images_dir, exist_ok=True)
os.makedirs(dst_sparse_dir, exist_ok=True)


# =========================
# 8. Copy kept images
# =========================

print("\nCopying kept RGB images...")

missing_images = []

for image_name in tqdm(sorted(kept_names), desc="Images", unit="img"):
    src_path = os.path.join(src_images_dir, image_name)
    dst_path = os.path.join(dst_images_dir, image_name)

    if os.path.exists(src_path):
        shutil.copy2(src_path, dst_path)
    else:
        missing_images.append(image_name)

if missing_images:
    print(f"Warning: missing {len(missing_images)} images.")
    print(missing_images[:10])


# =========================
# 9. Keep all depths
# =========================

print("\nCopying all depths...")

shutil.copytree(src_depths_dir, dst_depths_dir)

print(f"Copied all depths: {len(os.listdir(dst_depths_dir))}")


# =========================
# 10. Copy cameras.txt, depths.txt, points3D.ply
# =========================

for filename in ["cameras.txt", "depths.txt", "points3D.ply"]:
    src_file = os.path.join(src_sparse_dir, filename)
    dst_file = os.path.join(dst_sparse_dir, filename)

    if os.path.exists(src_file):
        shutil.copy2(src_file, dst_file)
        print(f"Copied {filename}")
    else:
        print(f"Warning: {filename} not found.")


# =========================
# 11. Filter images.txt
# =========================

src_images_txt = os.path.join(src_sparse_dir, "images.txt")
dst_images_txt = os.path.join(dst_sparse_dir, "images.txt")

with open(src_images_txt, "r") as f:
    lines = f.readlines()

output_lines = []
i = 0
kept_count = 0

while i < len(lines):
    line = lines[i]

    if line.startswith("#"):
        if line.startswith("# Number of images:"):
            output_lines.append(f"# Number of images: {len(kept_names)}\n")
        else:
            output_lines.append(line)
        i += 1
        continue

    if line.strip() == "":
        output_lines.append(line)
        i += 1
        continue

    parts = line.strip().split()

    if len(parts) >= 10:
        image_name = parts[-1]

        if image_name in kept_names:
            output_lines.append(line)

            # Keep the following POINTS2D / empty line
            if i + 1 < len(lines):
                output_lines.append(lines[i + 1])

            kept_count += 1

        i += 2
    else:
        i += 1

with open(dst_images_txt, "w") as f:
    f.writelines(output_lines)

print(f"\nFiltered images.txt: kept {kept_count} image records")


# =========================
# 12. Print check information
# =========================

print("\nDone.")
print(f"Output dataset: {dst_dir}")
print(f"Images copied: {len(os.listdir(dst_images_dir))}")
print(f"Depths copied: {len(os.listdir(dst_depths_dir))}")
print(f"images.txt records kept: {kept_count}")

print("\nCheck commands:")
print(f"ls {dst_dir}")
print(f"ls {dst_images_dir} | wc -l")
print(f"ls {dst_depths_dir} | wc -l")
print(f"grep -v '^#' {dst_images_txt} | grep -v '^$' | wc -l")
