"""Ablation: fixed-ratio window selection (thesis Section 5.3, Table 5.1).

Scores images as in quality_scoring_only.py, then keeps the best keep_ratio of every window of
10 consecutive frames. keep_ratio = 0.8 and 0.9 were tested on cave01; both lowered test PSNR
because they reduce multi-view coverage. The output is a list of kept image paths; the filtered
dataset itself was built with a separate copy script that is not included here.
"""

import os

# Avoid thread-count errors
os.environ["OMP_NUM_THREADS"] = "8"
os.environ["OPENBLAS_NUM_THREADS"] = "8"
os.environ["MKL_NUM_THREADS"] = "8"
os.environ["NUMEXPR_NUM_THREADS"] = "8"

import cv2
import numpy as np
import pandas as pd
from PIL import Image
from tqdm import tqdm


# =========================
# 1. Paths
# =========================

# Set GSSDF_DATA to the GS-SDF data folder and SCENE to the sequence name, e.g.
#   GSSDF_DATA=/path/to/GS-SDF/data SCENE=cave01 python <script>.py
DATA_DIR = os.environ.get("GSSDF_DATA", "data")
SCENE = os.environ.get("SCENE", "cave01")

image_dir = os.path.join(DATA_DIR, f"{SCENE}_colmap/images")

output_csv_ordered = os.path.join(DATA_DIR, f"{SCENE}_quality_scores_ordered.csv")
output_csv_sorted = os.path.join(DATA_DIR, f"{SCENE}_quality_scores_sorted.csv")

# Output list for window-based selection
output_filtered_txt = os.path.join(DATA_DIR, f"{SCENE}_filtered_90_window10.txt")

# Keep 9 of every 10 images (0.8 was used for the 80% variant)
keep_ratio = 0.9
window_size = 10


# =========================
# 2. Image loading and temporary grayscale conversion
# =========================

def read_gray_image(image_path):
    """
    Read the RGB image and convert it to grayscale in memory.
    Used only for computing metrics; the original image is not modified.
    """
    image = Image.open(image_path)
    img_np = np.array(image)

    if img_np.ndim == 3:
        if img_np.shape[2] == 4:
            img_np = cv2.cvtColor(img_np, cv2.COLOR_RGBA2GRAY)
        else:
            img_np = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)

    return img_np


# =========================
# 3. Sharpness, brightness and contrast
# =========================

def compute_sharpness(img_np):
    """
    Sharpness: variance of the Laplacian.
    """
    laplacian = cv2.Laplacian(img_np, cv2.CV_64F)
    return laplacian.var()


def compute_brightness(img_np):
    """
    Brightness: mean grey value.
    """
    return img_np.mean()


def compute_contrast(img_np):
    """
    Contrast: standard deviation of grey values.
    """
    return img_np.std()


# =========================
# 4. Normalisation and combined score
# =========================

def min_max_normalize(series):
    """
    Min-max normalisation.
    """
    min_v = series.min()
    max_v = series.max()

    if max_v - min_v == 0:
        return series * 0

    return (series - min_v) / (max_v - min_v)


def compute_quality_score(sharpness_norm, brightness_norm, contrast_norm):
    """
    Combined image quality score:
    Q = 0.5 * N_sharp + 0.3 * N_bright + 0.2 * N_contrast
    """
    return (
        0.5 * sharpness_norm +
        0.3 * brightness_norm +
        0.2 * contrast_norm
    )


# =========================
# 5. Main
# =========================

def main():
    images = sorted([
        os.path.join(image_dir, f)
        for f in os.listdir(image_dir)
        if f.lower().endswith(".png")
    ])

    print(f"Found {len(images)} images.")

    records = []

    for image_path in tqdm(images, desc="Scoring images", unit="image"):
        image_name = os.path.basename(image_path)
        frame_id = int(image_name.replace(".png", ""))

        img_np = read_gray_image(image_path)

        sharpness = compute_sharpness(img_np)
        brightness = compute_brightness(img_np)
        contrast = compute_contrast(img_np)

        records.append({
            "image_path": image_path,
            "image_name": image_name,
            "frame_id": frame_id,
            "sharpness": sharpness,
            "brightness": brightness,
            "contrast": contrast
        })

    df = pd.DataFrame(records)

    # Sort by frame number to restore temporal/trajectory order
    df = df.sort_values(by="frame_id").reset_index(drop=True)

    # Global normalisation
    df["sharpness_norm"] = min_max_normalize(df["sharpness"])
    df["brightness_norm"] = min_max_normalize(df["brightness"])
    df["contrast_norm"] = min_max_normalize(df["contrast"])

    # Combined score
    df["quality_score"] = compute_quality_score(
        df["sharpness_norm"],
        df["brightness_norm"],
        df["contrast_norm"]
    )

    # Save the full score table in frame order
    df.to_csv(output_csv_ordered, index=False)

    # Save the table sorted by quality score to inspect the best/worst images
    df_sorted = df.sort_values(by="quality_score", ascending=False).reset_index(drop=True)
    df_sorted.to_csv(output_csv_sorted, index=False)

    # =========================
    # 6. Window-based selection
    # =========================

    kept_segments = []

    for start in range(0, len(df), window_size):
        segment = df.iloc[start:start + window_size].copy()

        keep_num = int(len(segment) * keep_ratio)
        keep_num = max(1, keep_num)

        # Within each window, keep the keep_num highest-scoring images
        segment_kept = segment.sort_values(
            by="quality_score",
            ascending=False
        ).head(keep_num)

        kept_segments.append(segment_kept)

    kept_df = pd.concat(kept_segments, ignore_index=True)

    # Re-sort by frame_id so the output list keeps temporal order
    kept_df = kept_df.sort_values(by="frame_id").reset_index(drop=True)

    # Save the paths of the selected images
    kept_df["image_path"].to_csv(output_filtered_txt, index=False, header=False)

    # =========================
    # 7. Print statistics
    # =========================

    print("\nDone.")
    print(f"Total images: {len(df)}")
    print(f"Window size: {window_size}")
    print(f"Keep ratio per window: {keep_ratio}")
    print(f"Kept images: {len(kept_df)}")
    print(f"Removed images: {len(df) - len(kept_df)}")

    print(f"\nSaved ordered quality scores to: {output_csv_ordered}")
    print(f"Saved sorted quality scores to: {output_csv_sorted}")
    print(f"Saved window-based filtered list to: {output_filtered_txt}")

    print("\nTop 10 images by quality score:")
    print(df_sorted[[
        "image_name",
        "frame_id",
        "sharpness",
        "brightness",
        "contrast",
        "quality_score"
    ]].head(10))

    print("\nFirst 20 kept images in temporal order:")
    print(kept_df[[
        "image_name",
        "frame_id",
        "quality_score"
    ]].head(20))

    print("\nLast 20 kept images in temporal order:")
    print(kept_df[[
        "image_name",
        "frame_id",
        "quality_score"
    ]].tail(20))


if __name__ == "__main__":
    main()
