"""Ablation: remove only extreme image-quality outliers (thesis Table 5.1).

Removes frames with Q < 0.15 or N_bright < 0.05, at most 5% of all frames, and filters
images/ and sparse/0/images.txt accordingly. On cave01 this raised test PSNR slightly
(19.45 -> 19.50 dB); adding pose-continuity checks gave the larger gain.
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
dst_dir = os.path.join(DATA_DIR, f"{SCENE}_colmap_clean_badframe")

quality_csv = os.path.join(DATA_DIR, f"{SCENE}_quality_scores_ordered.csv")

removed_txt = os.path.join(DATA_DIR, f"{SCENE}_removed_badframes.txt")
kept_txt = os.path.join(DATA_DIR, f"{SCENE}_kept_clean_badframe.txt")

src_images_dir = os.path.join(src_dir, "images")
src_depths_dir = os.path.join(src_dir, "depths")
src_sparse_dir = os.path.join(src_dir, "sparse", "0")

dst_images_dir = os.path.join(dst_dir, "images")
dst_depths_dir = os.path.join(dst_dir, "depths")
dst_sparse_dir = os.path.join(dst_dir, "sparse", "0")


# =========================
# 2. Outlier criteria
# =========================

# Combined quality score too low
quality_threshold = 0.15

# Threshold for extremely dark images
brightness_threshold = 0.05

# Remove at most 5% to preserve view coverage
max_remove_ratio = 0.05


# =========================
# 3. Load quality scores and select outlier frames
# =========================

df = pd.read_csv(quality_csv)

# Extreme outlier frames:
# 1) very low combined quality score;
# 2) extremely low brightness.
# Note: sharpness_norm or contrast_norm alone are not used for removal,
# since underground scenes are weakly textured; low sharpness/contrast does not make a frame useless.
bad_mask = (
    (df["quality_score"] < quality_threshold) |
    (df["brightness_norm"] < brightness_threshold)
)

bad_df = df[bad_mask].copy()

# Cap the number of removals at 5% of all images
max_remove_num = int(len(df) * max_remove_ratio)

if len(bad_df) > max_remove_num:
    print(f"Warning: bad frames exceed max_remove_ratio. Limit removal to {max_remove_num} frames.")
    bad_df = bad_df.sort_values(by="quality_score", ascending=True).head(max_remove_num)

bad_names = set(bad_df["image_name"].tolist())

kept_df = df[~df["image_name"].isin(bad_names)].copy()
kept_names = set(kept_df["image_name"].tolist())


# =========================
# 4. Print outlier statistics
# =========================

print("Bad-frame cleaning setting:")
print(f"Total images: {len(df)}")
print(f"Quality threshold: {quality_threshold}")
print(f"Brightness threshold: {brightness_threshold}")
print(f"Max remove ratio: {max_remove_ratio}")
print(f"Removed images: {len(bad_df)}")
print(f"Kept images: {len(kept_df)}")

print("\nLowest removed frames:")
print(bad_df[[
    "image_name",
    "frame_id",
    "sharpness_norm",
    "brightness_norm",
    "contrast_norm",
    "quality_score"
]].sort_values(by="quality_score").head(20))

bad_df.to_csv(removed_txt, index=False)
kept_df["image_path"].to_csv(kept_txt, index=False, header=False)

print(f"\nSaved removed frame list to: {removed_txt}")
print(f"Saved kept frame list to: {kept_txt}")


# =========================
# 5. Create output directories
# =========================

if os.path.exists(dst_dir):
    print(f"\nWarning: {dst_dir} already exists. It will be removed.")
    shutil.rmtree(dst_dir)

os.makedirs(dst_images_dir, exist_ok=True)
os.makedirs(dst_sparse_dir, exist_ok=True)


# =========================
# 6. Copy kept images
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
# 7. Keep all depths
# =========================

print("\nCopying all depths...")

shutil.copytree(src_depths_dir, dst_depths_dir)

print(f"Copied all depths: {len(os.listdir(dst_depths_dir))}")


# =========================
# 8. Copy cameras.txt, depths.txt, points3D.ply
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
# 9. Filter images.txt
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
# 10. Print check information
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
