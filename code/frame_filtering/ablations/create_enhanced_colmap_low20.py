"""Ablation: enhance the 20% lowest-quality images instead of removing them (thesis Table 5.1).

Applies gamma correction, CLAHE on the LAB L channel and mild sharpening depending on which
metric is low. On cave01 this lowered test PSNR, most likely because per-frame enhancement
breaks colour consistency across views.
"""

import os

# Avoid OMP_NUM_THREADS errors
os.environ["OMP_NUM_THREADS"] = "8"
os.environ["OPENBLAS_NUM_THREADS"] = "8"
os.environ["MKL_NUM_THREADS"] = "8"
os.environ["NUMEXPR_NUM_THREADS"] = "8"

import cv2
import shutil
import numpy as np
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
dst_dir = os.path.join(DATA_DIR, f"{SCENE}_colmap_enhance_low20")

quality_csv = os.path.join(DATA_DIR, f"{SCENE}_quality_scores_ordered.csv")

src_images_dir = os.path.join(src_dir, "images")
dst_images_dir = os.path.join(dst_dir, "images")

# Enhance the lowest-quality 20% of images
enhance_ratio = 0.2


# =========================
# 2. Image enhancement functions
# =========================

def gamma_enhance_l_channel(l_channel, gamma=0.75):
    """
    Gamma brightness enhancement.
    gamma < 1 brightens dark regions.
    """
    l_norm = l_channel.astype(np.float32) / 255.0
    l_gamma = np.power(l_norm, gamma) * 255.0
    return np.clip(l_gamma, 0, 255).astype(np.uint8)


def clahe_enhance_l_channel(l_channel, clip_limit=2.0, tile_grid_size=(8, 8)):
    """
    CLAHE local contrast enhancement.
    """
    clahe = cv2.createCLAHE(
        clipLimit=clip_limit,
        tileGridSize=tile_grid_size
    )
    return clahe.apply(l_channel)


def unsharp_mask(rgb_img, amount=0.35, kernel_size=(5, 5)):
    """
    Mild sharpening.
    Keep amount small to avoid artefacts.
    """
    blur = cv2.GaussianBlur(rgb_img, kernel_size, 0)
    sharpened = cv2.addWeighted(rgb_img, 1.0 + amount, blur, -amount, 0)
    return np.clip(sharpened, 0, 255).astype(np.uint8)


def enhance_image(image_path, row):
    """
    Mildly enhance a low-quality image according to its quality metrics.
    """
    img_bgr = cv2.imread(image_path, cv2.IMREAD_COLOR)

    if img_bgr is None:
        print(f"Warning: failed to read {image_path}")
        return

    # OpenCV loads images as BGR
    img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)

    # Convert to LAB and enhance only the L channel to limit colour shifts
    lab = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2LAB)
    l, a, b = cv2.split(lab)

    enhanced = False

    # Low brightness: gamma correction
    if row["brightness_norm"] < 0.25:
        l = gamma_enhance_l_channel(l, gamma=0.75)
        enhanced = True

    # Low contrast: CLAHE local contrast enhancement
    if row["contrast_norm"] < 0.25:
        l = clahe_enhance_l_channel(l, clip_limit=2.0, tile_grid_size=(8, 8))
        enhanced = True

    # Merge LAB channels
    lab_enhanced = cv2.merge([l, a, b])
    img_rgb_enhanced = cv2.cvtColor(lab_enhanced, cv2.COLOR_LAB2RGB)

    # Low sharpness: mild sharpening
    if row["sharpness_norm"] < 0.25:
        img_rgb_enhanced = unsharp_mask(img_rgb_enhanced, amount=0.25)
        enhanced = True

    if enhanced:
        img_bgr_enhanced = cv2.cvtColor(img_rgb_enhanced, cv2.COLOR_RGB2BGR)
        cv2.imwrite(image_path, img_bgr_enhanced)


# =========================
# 3. Main
# =========================

def main():
    # Remove an old enhanced dataset
    if os.path.exists(dst_dir):
        print(f"Warning: {dst_dir} already exists. It will be removed.")
        shutil.rmtree(dst_dir)

    # Copy the full original dataset
    print("Copying original dataset...")
    shutil.copytree(src_dir, dst_dir)

    # Load the quality score table
    df = pd.read_csv(quality_csv)

    # Sort by combined score and select the lowest 20%
    df_low = df.sort_values(by="quality_score", ascending=True).head(
        int(len(df) * enhance_ratio)
    )

    print("\nEnhancement setting:")
    print(f"Total images: {len(df)}")
    print(f"Enhance ratio: {enhance_ratio}")
    print(f"Images to enhance: {len(df_low)}")

    # Count each degradation type
    low_brightness_count = (df_low["brightness_norm"] < 0.25).sum()
    low_contrast_count = (df_low["contrast_norm"] < 0.25).sum()
    low_sharpness_count = (df_low["sharpness_norm"] < 0.25).sum()

    print("\nLow-quality type statistics:")
    print(f"Low brightness images: {low_brightness_count}")
    print(f"Low contrast images: {low_contrast_count}")
    print(f"Low sharpness images: {low_sharpness_count}")

    # Enhance the low-quality images
    print("\nEnhancing low-quality images...")

    for _, row in tqdm(df_low.iterrows(), total=len(df_low), desc="Enhancing", unit="img"):
        image_name = row["image_name"]
        image_path = os.path.join(dst_images_dir, image_name)
        enhance_image(image_path, row)

    print("\nDone.")
    print(f"Enhanced dataset saved to: {dst_dir}")
    print(f"Images count: {len(os.listdir(dst_images_dir))}")
    print(f"Depths count: {len(os.listdir(os.path.join(dst_dir, 'depths')))}")

    print("\nCheck RGB example:")
    print(f"python - <<'PY'\nfrom PIL import Image\nimg = Image.open('{os.path.join(dst_images_dir, df_low.iloc[0]['image_name'])}')\nprint(img.mode, img.size)\nPY")


if __name__ == "__main__":
    main()
