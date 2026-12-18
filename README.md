# Visual–LiDAR 3D Modeling of Underground Spaces

**FAST-LIVO2 vs. GS-SDF on tunnels, mines and caves, with image-quality and pose-continuity frame filtering**

B.Eng. thesis · Remote Sensing Science and Technology · China University of Mining and Technology–Beijing · June 2026
Author: **Runze Tian** · Supervisor: Assoc. Prof. Zhihua Xu

📄 [Thesis PDF](thesis/Tian_2026_BEng_thesis.pdf) (in Chinese; English abstract on page 2) · 🧩 [Code](code/) · ⚙️ [Configs](configs/) · 🛠️ [How to run](docs/workflow.md)

![FAST-LIVO2 point clouds, real images and GS-SDF renderings in three underground scenes](figures/rendering_comparison.jpg)

## Overview

Underground spaces are hard to map: low light, weak texture, repetitive structures and no GNSS degrade both camera images and LiDAR registration. This thesis compares two representative visual–LiDAR methods on three public underground datasets:

- **[FAST-LIVO2](https://github.com/hku-mars/FAST-LIVO2)**, a tightly coupled LiDAR–inertial–visual odometry that outputs trajectories and point cloud maps.
- **[GS-SDF](https://arxiv.org/abs/2503.10170)**, which combines LiDAR-augmented 3D Gaussian Splatting with a neural SDF to produce continuous meshes and photorealistic renderings.

Because the two methods expect different inputs, I built a data pipeline that feeds FAST-LIVO2 poses and point clouds into GS-SDF, then evaluated both on trajectory accuracy, geometric error, map quality, rendering quality and runtime. Finally, I designed a conservative abnormal-frame removal step that improves GS-SDF rendering in caves.

## Pipeline

```mermaid
flowchart LR
    A["Raw data<br/>HILTI 2023 · MIN3D · SuperLoc<br/>images · LiDAR · IMU"] --> B["Pre-processing<br/>topic and format checks<br/>MIN3D files to ROS bag<br/>MEI to pinhole remapping"]
    B --> C["FAST-LIVO2<br/>LiDAR–inertial–visual odometry"]
    C --> D["Trajectory<br/>point cloud map"]
    C --> E["Re-recorded bag<br/>camera and LiDAR poses<br/>images, body-frame clouds"]
    E --> F["ROS bag to COLMAP format<br/>images, cameras.txt<br/>images.txt, depths"]
    F --> H["GS-SDF<br/>3D Gaussians + neural SDF"]
    F -.->|Chapter 5| G["Abnormal-frame removal<br/>image quality + pose continuity"]
    G -.-> H
    H --> I["Mesh, renderings<br/>PSNR · SSIM · LPIPS"]
```

Dataset-specific adaptation:

| Dataset | Scene | Main adaptation work |
|---|---|---|
| HILTI 2023 underground | Underground corridors | Adjusted HILTI 2022 configuration to the 2023 camera model, topics, intrinsics and extrinsics |
| MIN3D | Mine tunnels | Rebuilt a ROS bag from RGB images, Livox `.ply` clouds and IMU CSV files; time alignment; conversion to Livox `CustomMsg`; range filtering (0.5–60 m) |
| SuperLoc | Natural caves | Remapped MEI omnidirectional images to virtual pinhole images (640 × 480) with OpenCV `omnidir` |

## Key findings

- **FAST-LIVO2 is the more accurate geometric front end.** Against official reference maps, it had lower mean, RMS and standard deviation of error than GS-SDF in all six MIN3D and SuperLoc scenes.
- **GS-SDF gives the better final model.** Its absolute distance errors are larger, but it produces continuous meshes and novel-view renderings that point clouds cannot provide.
- **Scene difficulty matters a lot.** Rendering quality drops from over 30 dB test PSNR in most HILTI sequences to about 19–21 dB in caves.
- **GS-SDF costs about 4–5× more time.** A sequence took roughly 10 min with FAST-LIVO2 and roughly 40 min with GS-SDF, including training, mesh extraction and evaluation.
- **Removing a few bad frames helps; removing many hurts.** Dropping only about 1–2% of frames raised cave test PSNR by 0.06–0.48 dB. Fixed-ratio subsampling and per-frame image enhancement both made results worse, because they weaken multi-view coverage and colour consistency.

![Overall maps: FAST-LIVO2 point clouds vs. GS-SDF meshes](figures/overall_maps.jpg)
*Overall maps (HILTI site3_handheld_3, MIN3D und5, SuperLoc cave04 stable segment).*

## Results

### Trajectory accuracy (FAST-LIVO2, absolute pose error)

| Dataset | Sequence | RMSE (m) | Mean (m) | Max (m) |
|---|---|---|---|---|
| HILTI 2023 | site3_handheld_1 | 0.0111 | 0.0106 | 0.0158 |
| | site3_handheld_2 | 0.0406 | 0.0377 | 0.0683 |
| | site3_handheld_3 | 0.0845 | 0.0722 | 0.1683 |
| | site3_handheld_4 | 0.0328 | 0.0318 | 0.0441 |
| SuperLoc | cave01 | 0.2262 | 0.2045 | 0.7423 |
| | cave02 (≈300 s stable segment) | 0.2223 | 0.1979 | 0.7806 |
| | cave04 (≈500 s stable segment) | 0.1730 | 0.1481 | 0.5695 |

MIN3D has no ground-truth trajectory suitable for this evaluation.

### Absolute geometric error against reference maps (cloud-to-cloud)

| Dataset | Scene | FAST-LIVO2 Mean / RMS (m) | GS-SDF Mean / RMS (m) |
|---|---|---|---|
| MIN3D | und1 | 0.1366 / 0.1843 | 0.1478 / 0.2073 |
| | und2 | 0.0304 / 0.0702 | 0.0415 / 0.0946 |
| | und5 | 0.0194 / 0.0381 | 0.0650 / 0.1188 |
| SuperLoc | cave01 | 0.0985 / 0.1121 | 0.1339 / 0.2154 |
| | cave02 (stable segment) | 0.1087 / 0.1283 | 0.2002 / 0.3160 |
| | cave04 (stable segment) | 0.0881 / 0.0991 | 0.1999 / 0.2873 |

Results were registered to the reference map in CloudCompare (manual coarse alignment, then ICP). GS-SDF meshes were sampled to point clouds before computing distances.

![Geometric error heatmaps](figures/geometry_error_heatmaps.jpg)
*Cloud-to-cloud distance to the reference map in metres (blue = small, red = large). Large errors concentrate at edges, sparse far-end regions and areas with inconsistent coverage.*

### Rendering quality (GS-SDF, test views)

| Dataset | Scene | PSNR ↑ | SSIM ↑ | LPIPS ↓ |
|---|---|---|---|---|
| HILTI 2023 | site3_handheld_1 | 31.18 | 0.9352 | 0.2084 |
| | site3_handheld_2 | 31.64 | 0.9361 | 0.2276 |
| | site3_handheld_3 | 30.53 | 0.9254 | 0.2487 |
| | site3_handheld_4 | 28.29 | 0.9063 | 0.2593 |
| MIN3D | und1 | 29.59 | 0.8218 | 0.4477 |
| | und2 | 29.23 | 0.8299 | 0.4474 |
| | und5 | 27.35 | 0.8095 | 0.4616 |
| SuperLoc | cave01 | 19.45 | 0.7825 | 0.4722 |
| | cave02 | 20.52 | 0.7749 | 0.4941 |
| | cave04 | 20.90 | 0.8381 | 0.4460 |

## Abnormal-frame removal for GS-SDF

Low-quality images and local pose jumps break multi-view consistency in GS-SDF. Each frame is scored on two aspects.

**Image quality.** Sharpness (variance of the Laplacian), brightness (mean grey value) and contrast (grey-value standard deviation) are min–max normalised and combined:

$$Q = 0.5\,N_{\text{sharp}} + 0.3\,N_{\text{bright}} + 0.2\,N_{\text{contrast}}$$

**Pose continuity.** From the COLMAP world-to-camera poses, the camera centre is $C_i = -R_i^{\top} t_i$. Between neighbouring frames, the translation is $d_i = \lVert C_i - C_{i-1} \rVert_2$ and the rotation angle is $\theta_i = \arccos\big((\operatorname{tr}(R_{i-1}^{\top} R_i) - 1)/2\big)$.

Steps above a robust threshold, $\min(\text{median} + 5 \cdot 1.4826 \cdot \text{MAD},\ q_{99.5\%})$, become pose-jump candidates. A frame is removed if any of these holds:

- $Q < 0.15$ or $N_{\text{bright}} < 0.05$
- it is a pose-jump candidate with $d_i > 1.5$ m
- it is a pose-jump candidate with $d_i > 1.0$ m and $\theta_i > 20^\circ$
- it is a pose-jump candidate with $\theta_i > 35^\circ$

At most 3% of all frames are removed (frames failing both checks first, then pose jumps, then image outliers). All depth point clouds are kept, and `images.txt` is updated to match the remaining images. The implementation is in [`code/frame_filtering/`](code/frame_filtering/).

**Strategy comparison on cave01 (test PSNR, baseline 19.45 dB):**

| Strategy | Images | Test PSNR |
|---|---|---|
| Original data | 2197 | 19.45 |
| Keep best 80% per 10-frame window | 1757 | 18.79 |
| Keep best 90% per 10-frame window | 1977 | 19.28 |
| Enhance low-quality images | 2197 | 19.39 |
| Remove extreme low-quality images only | 2184 | 19.50 |
| **Remove image + pose outliers** | **2169** | **19.75** |

**Joint removal on three cave sequences:**

| Scene | Frames removed | Test PSNR before → after |
|---|---|---|
| cave01 | 28 of 2197 (1.27%) | 19.45 → 19.75 (+0.30 dB) |
| cave02 | 16 of 711 (2.25%) | 20.52 → 21.00 (+0.48 dB) |
| cave04 | 23 of 2380 (0.97%) | 20.90 → 20.96 (+0.06 dB) |

SSIM and LPIPS changed only marginally (by at most 0.008). The gain is mainly at the pixel level: cave renderings remain blurry because of low light, weak texture and limited view coverage, which frame filtering alone cannot fix. Better lighting and exposure during capture, quality-weighted supervision and stronger LiDAR constraints are the natural next steps.

## Experimental environment

Ubuntu 20.04 · ROS Noetic · Python 3.8 · CUDA 11.8 · PyTorch 2.0.0 · NVIDIA RTX 4080 SUPER (32 GB vGPU) · 12 vCPU Intel Xeon Platinum 8352V

## Repository structure

```
code/
  data_adaptation/
    min3d_to_fullbag_custommsg.py    MIN3D images, Livox clouds and IMU -> ROS bag
    superloc_convert_mei_remap.py    SuperLoc MEI fisheye images -> virtual pinhole bag
  frame_filtering/
    quality_scoring_only.py          image quality score Q per frame
    pose_anomaly_check.py            pose-jump candidates from COLMAP poses
    create_clean_img_pose_colmap.py  filtered GS-SDF dataset (final method)
    ablations/                       window selection, image enhancement, image-only removal
configs/
  fast_livo2/                        FAST-LIVO2 configs for HILTI 2023, MIN3D and SuperLoc
  gs_sdf/                            GS-SDF training configs
docs/workflow.md                     step-by-step commands
figures/                             figures used in this README
thesis/                              thesis PDF
```

The frame-filtering scripts need Python 3 with `opencv-python`, `numpy`, `pandas`, `pillow` and `tqdm`. Paths are set through environment variables, for example:

```bash
export GSSDF_DATA=/path/to/GS-SDF/data SCENE=cave01
python code/frame_filtering/quality_scoring_only.py
python code/frame_filtering/pose_anomaly_check.py
python code/frame_filtering/create_clean_img_pose_colmap.py
```

The data-adaptation scripts need ROS Noetic; MIN3D conversion also needs `livox_ros_driver` and `plyfile`, and SuperLoc remapping needs `opencv-contrib-python`. See [docs/workflow.md](docs/workflow.md) for the full pipeline.

## Data

All experiments use public datasets: the HILTI SLAM Challenge 2023 dataset, the MIN3D dataset and SuperLoc cave sequences. Please obtain them from their original sources.

## Acknowledgements

I thank my supervisor, Assoc. Prof. Zhihua Xu, for his guidance. This work builds on the open-source FAST-LIVO2 and GS-SDF projects and on the HILTI, MIN3D and SuperLoc datasets; credit goes to their authors.

## Citation

```bibtex
@thesis{tian2026underground,
  author = {Tian, Runze},
  title  = {Research on 3D Modeling Methods for Underground Spaces Based on Visual-LiDAR Fusion},
  type   = {B.Eng. thesis},
  school = {China University of Mining and Technology-Beijing},
  year   = {2026},
  note   = {In Chinese}
}
```

## Contact

Runze Tian · M.Sc. Cartography (Erasmus Mundus), Technical University of Munich · rz.tian@tum.de
