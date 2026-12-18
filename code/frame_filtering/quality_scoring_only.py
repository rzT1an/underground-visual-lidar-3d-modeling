"""Score every image of a GS-SDF COLMAP-style dataset (thesis Section 5.2.1).

Sharpness = variance of the Laplacian, brightness = mean grey value, contrast = grey-value
standard deviation. Each metric is min-max normalised and combined as
    Q = 0.5 * N_sharp + 0.3 * N_bright + 0.2 * N_contrast

Input : <GSSDF_DATA>/<SCENE>_colmap/images/*.png
Output: <GSSDF_DATA>/<SCENE>_quality_scores_ordered.csv  (frame order)
        <GSSDF_DATA>/<SCENE>_quality_scores_sorted.csv   (lowest score first)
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
    A higher variance means stronger edges and detail.
    """
    laplacian = cv2.Laplacian(img_np, cv2.CV_64F)
    return laplacian.var()


def compute_brightness(img_np):
    """
    Brightness: mean grey value.
    A higher mean means a brighter image.
    """
    return img_np.mean()


def compute_contrast(img_np):
    """
    Contrast: standard deviation of grey values.
    A higher standard deviation means a richer tonal range.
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

    # Sort by frame number to keep temporal/trajectory order
    df = df.sort_values(by="frame_id").reset_index(drop=True)

    # Normalise each metric separately
    df["sharpness_norm"] = min_max_normalize(df["sharpness"])
    df["brightness_norm"] = min_max_normalize(df["brightness"])
    df["contrast_norm"] = min_max_normalize(df["contrast"])

    # Combined quality score
    df["quality_score"] = compute_quality_score(
        df["sharpness_norm"],
        df["brightness_norm"],
        df["contrast_norm"]
    )

    # Save the full score table in frame order
    df.to_csv(output_csv_ordered, index=False)

    # Save the table sorted by quality score (lowest first) to find poor images
    df_sorted = df.sort_values(by="quality_score", ascending=True).reset_index(drop=True)
    df_sorted.to_csv(output_csv_sorted, index=False)

    print("\nDone.")
    print(f"Total images: {len(df)}")
    print(f"Saved ordered quality scores to: {output_csv_ordered}")
    print(f"Saved sorted quality scores to: {output_csv_sorted}")

    print("\nLowest 10 images by quality score:")
    print(df_sorted[[
        "image_name",
        "frame_id",
        "sharpness",
        "brightness",
        "contrast",
        "sharpness_norm",
        "brightness_norm",
        "contrast_norm",
        "quality_score"
    ]].head(10))

    print("\nHighest 10 images by quality score:")
    print(df_sorted[[
        "image_name",
        "frame_id",
        "sharpness",
        "brightness",
        "contrast",
        "sharpness_norm",
        "brightness_norm",
        "contrast_norm",
        "quality_score"
    ]].tail(10))


if __name__ == "__main__":
    main()
