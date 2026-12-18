<div align="center">

# Visual–LiDAR 3D Modeling of Underground Spaces

**FAST-LIVO2 vs. GS-SDF in tunnels, mines and caves,<br>with image-quality and pose-continuity frame filtering**

Runze Tian · B.Eng. thesis in Remote Sensing Science and Technology<br>
China University of Mining and Technology–Beijing · 2026 · Supervisor: Assoc. Prof. Zhihua Xu

[📄 Thesis (PDF)](thesis/Tian_2026_BEng_thesis.pdf) &nbsp;·&nbsp; [🧩 Code](code/) &nbsp;·&nbsp; [⚙️ Configs](configs/) &nbsp;·&nbsp; [🛠️ How to run](docs/workflow.md) &nbsp;·&nbsp; [📑 Citation](#citation)

![Ubuntu 20.04](https://img.shields.io/badge/Ubuntu-20.04-E95420?logo=ubuntu&logoColor=white)
![ROS Noetic](https://img.shields.io/badge/ROS-Noetic-22314E?logo=ros&logoColor=white)
![Python 3.8](https://img.shields.io/badge/Python-3.8-3776AB?logo=python&logoColor=white)
![PyTorch 2.0](https://img.shields.io/badge/PyTorch-2.0-EE4C2C?logo=pytorch&logoColor=white)
![CUDA 11.8](https://img.shields.io/badge/CUDA-11.8-76B900?logo=nvidia&logoColor=white)

</div>

<p align="center">
  <img src="figures/rendering_comparison.jpg" width="100%" alt="FAST-LIVO2 point clouds, real images and GS-SDF renderings in three underground scenes">
</p>
<p align="center"><sub>FAST-LIVO2 point clouds (top), real camera images (middle) and GS-SDF renderings (bottom) in a corridor, a mine tunnel and a cave.</sub></p>

## Overview

Underground spaces are hard to map: low light, weak texture, repetitive structures and no GNSS degrade both camera images and LiDAR registration. This thesis compares two representative visual–LiDAR methods on three public underground datasets:

- **[FAST-LIVO2](https://github.com/hku-mars/FAST-LIVO2)**, a tightly coupled LiDAR–inertial–visual odometry that outputs trajectories and point cloud maps;
- **[GS-SDF](https://arxiv.org/abs/2503.10170)**, which combines LiDAR-augmented 3D Gaussian Splatting with a neural SDF to produce continuous meshes and photorealistic renderings.

**What I did**

- **Built one data chain for three different datasets**, adapting each to FAST-LIVO2 and feeding its poses and LiDAR clouds into GS-SDF.
- **Evaluated both methods** on trajectory accuracy, absolute geometric error, map quality, rendering quality and runtime.
- **Designed a conservative abnormal-frame filter** that raises GS-SDF test PSNR in caves by up to 0.48 dB while removing at most 2.3% of frames.

## Pipeline

<p align="center">
  <img src="figures/pipeline.png" width="100%" alt="Pipeline: three input datasets are adapted for FAST-LIVO2, whose trajectory and point cloud map are evaluated directly; its output is also converted to COLMAP format, optionally filtered for degraded frames, and reconstructed with GS-SDF into a mesh and novel-view renderings; both methods are compared on trajectory, geometry, rendering quality and runtime.">
</p>

<details>
<summary><b>Dataset adaptation details</b></summary>
<br>

| Dataset | Scene | Adaptation |
|---|---|---|
| HILTI 2023 underground | Underground corridors | Adjusted the HILTI 2022 configuration to the 2023 camera model, topics, intrinsics and extrinsics |
| MIN3D | Mine tunnels | Rebuilt a ROS bag from RGB images, Livox `.ply` clouds and IMU CSV files; time alignment; conversion to Livox `CustomMsg`; range filtering (0.5–60 m) |
| SuperLoc | Natural caves | Remapped MEI omnidirectional images to virtual pinhole images (640 × 480) with OpenCV `omnidir` |

</details>

## Results

### At a glance

| | HILTI 2023 | MIN3D | SuperLoc |
|---|:---:|:---:|:---:|
| Sequences | 4 corridors | 3 mine tunnels | 3 caves |
| FAST-LIVO2 trajectory RMSE | 1.1–8.5 cm | no ground truth | 17.3–22.6 cm |
| Mean error vs. reference map, FAST-LIVO2 | no reference map¹ | **1.9–13.7 cm** | **8.8–10.9 cm** |
| Mean error vs. reference map, GS-SDF | no reference map¹ | 4.2–14.8 cm | 13.4–20.0 cm |
| GS-SDF test PSNR | 28.29–31.64 dB | 27.35–29.59 dB | 19.45–20.90 dB |

<sub>¹ For HILTI, FAST-LIVO2 points were compared with the GS-SDF mesh instead (cloud-to-mesh mean 1.8–4.8 cm). This measures how consistent the two results are, not absolute accuracy.</sub>

### Key findings

- **FAST-LIVO2 is the more accurate geometric front end.** It had lower mean, RMS and standard deviation of error than GS-SDF in all six scenes with a reference map.
- **GS-SDF gives the more complete model.** Its distance errors are larger, but it produces continuous meshes and novel-view renderings that a point cloud cannot.
- **Scene difficulty dominates rendering quality.** Test PSNR falls from about 30 dB in corridors to about 20 dB in caves.
- **GS-SDF costs about 4–5× more time.** One sequence took roughly 10 min with FAST-LIVO2 and roughly 40 min with GS-SDF, including training, mesh extraction and evaluation.

<p align="center">
  <img src="figures/overall_maps.jpg" width="100%" alt="Overall maps: FAST-LIVO2 point clouds vs. GS-SDF meshes">
</p>
<p align="center"><sub>Overall maps of HILTI site3_handheld_3, MIN3D und5 and the stable segment of SuperLoc cave04.</sub></p>

<p align="center">
  <img src="figures/geometry_error_heatmaps.jpg" width="90%" alt="Cloud-to-cloud error heatmaps against the reference maps">
</p>
<p align="center"><sub>Cloud-to-cloud distance to the reference map in metres (blue = small, red = large). Large errors concentrate at edges, sparse far-end regions and areas with inconsistent coverage.</sub></p>

<details>
<summary><b>Per-sequence results</b></summary>

#### Trajectory accuracy (FAST-LIVO2, absolute pose error)

| Dataset | Sequence | RMSE (m) | Mean (m) | Max (m) |
|---|---|---:|---:|---:|
| HILTI 2023 | site3_handheld_1 | 0.0111 | 0.0106 | 0.0158 |
| | site3_handheld_2 | 0.0406 | 0.0377 | 0.0683 |
| | site3_handheld_3 | 0.0845 | 0.0722 | 0.1683 |
| | site3_handheld_4 | 0.0328 | 0.0318 | 0.0441 |
| SuperLoc | cave01 | 0.2262 | 0.2045 | 0.7423 |
| | cave02 (≈300 s stable segment) | 0.2223 | 0.1979 | 0.7806 |
| | cave04 (≈500 s stable segment) | 0.1730 | 0.1481 | 0.5695 |

#### Absolute geometric error against reference maps (cloud-to-cloud)

| Dataset | Scene | FAST-LIVO2 Mean / RMS (m) | GS-SDF Mean / RMS (m) |
|---|---|---:|---:|
| MIN3D | und1 | 0.1366 / 0.1843 | 0.1478 / 0.2073 |
| | und2 | 0.0304 / 0.0702 | 0.0415 / 0.0946 |
| | und5 | 0.0194 / 0.0381 | 0.0650 / 0.1188 |
| SuperLoc | cave01 | 0.0985 / 0.1121 | 0.1339 / 0.2154 |
| | cave02 (stable segment) | 0.1087 / 0.1283 | 0.2002 / 0.3160 |
| | cave04 (stable segment) | 0.0881 / 0.0991 | 0.1999 / 0.2873 |

Results were registered to the reference map in CloudCompare (manual coarse alignment, then ICP). GS-SDF meshes were sampled to point clouds before computing distances.

#### Spatial consistency on HILTI (FAST-LIVO2 points to GS-SDF mesh, cloud-to-mesh)

| Sequence | Mean (m) | RMS (m) |
|---|---:|---:|
| site3_handheld_1 | 0.0201 | 0.0388 |
| site3_handheld_2 | 0.0215 | 0.0426 |
| site3_handheld_3 | 0.0184 | 0.0416 |
| site3_handheld_4 | 0.0482 | 0.1002 |

#### Rendering quality (GS-SDF, test views)

| Dataset | Scene | PSNR ↑ | SSIM ↑ | LPIPS ↓ |
|---|---|---:|---:|---:|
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

</details>

## Abnormal-frame removal for GS-SDF

In caves, dark or blurred images and local pose jumps break the multi-view consistency that GS-SDF relies on. The filter scores every frame on two aspects and removes only clear outliers.

**1 · Image quality.** Sharpness (variance of the Laplacian), brightness (mean grey value) and contrast (grey-value standard deviation) are min–max normalised and combined:

```math
Q = 0.5\,N_{\mathrm{sharp}} + 0.3\,N_{\mathrm{bright}} + 0.2\,N_{\mathrm{contrast}}
```

**2 · Pose continuity.** From the COLMAP world-to-camera poses, compute the camera centre, and between neighbouring frames the translation and rotation angle:

```math
C_i = -R_i^{\top} t_i, \qquad d_i = \lVert C_i - C_{i-1} \rVert_2, \qquad \theta_i = \arccos\left(\frac{\mathrm{tr}\left(R_{i-1}^{\top} R_i\right) - 1}{2}\right)
```

Steps above a robust threshold become pose-jump candidates:

```math
\tau = \min\left(\mathrm{median} + 5 \cdot 1.4826 \cdot \mathrm{MAD},\; q_{0.995}\right)
```

**3 · Removal rules**

| Check | A frame is removed if |
|---|---|
| Image outlier | $`Q < 0.15`$ or $`N_{\mathrm{bright}} < 0.05`$ |
| Pose jump (candidates above $`\tau`$) | $`d_i > 1.5`$ m, or $`d_i > 1.0`$ m and $`\theta_i > 20^{\circ}`$, or $`\theta_i > 35^{\circ}`$ |
| Budget | At most 3% of all frames; frames failing both checks go first, then pose jumps, then image outliers |

All depth point clouds are kept, and `images.txt` is updated to match the remaining images. Implementation: [`code/frame_filtering/`](code/frame_filtering/).

**Why conservative?** On cave01, removing many frames or editing images made results worse:

| Strategy | Images | Test PSNR (dB) |
|---|---:|---:|
| Original data | 2197 | 19.45 |
| Keep best 80% per 10-frame window | 1757 | 18.79 |
| Keep best 90% per 10-frame window | 1977 | 19.28 |
| Enhance low-quality images | 2197 | 19.39 |
| Remove extreme low-quality images only | 2184 | 19.50 |
| **Remove image + pose outliers** | **2169** | **19.75** |

Fixed-ratio subsampling weakens multi-view coverage, and per-frame enhancement breaks colour consistency between views.

**Results on three caves**

| Scene | Frames removed | Test PSNR before → after |
|---|---:|---:|
| cave01 | 28 of 2197 (1.27%) | 19.45 → 19.75 (+0.30 dB) |
| cave02 | 16 of 711 (2.25%) | 20.52 → 21.00 (+0.48 dB) |
| cave04 | 23 of 2380 (0.97%) | 20.90 → 20.96 (+0.06 dB) |

SSIM and LPIPS changed only marginally (by at most 0.008), so the gain is mainly at the pixel level. Cave renderings stay blurry because of low light, weak texture and limited view coverage, which frame filtering alone cannot fix. Better lighting and exposure during capture, quality-weighted supervision and stronger LiDAR constraints are natural next steps.

## Repository structure

```
code/
├── data_adaptation/
│   ├── min3d_to_fullbag_custommsg.py     MIN3D images, Livox clouds and IMU → ROS bag
│   └── superloc_convert_mei_remap.py     SuperLoc MEI fisheye → virtual pinhole bag
└── frame_filtering/
    ├── quality_scoring_only.py           image quality score Q per frame
    ├── pose_anomaly_check.py             pose-jump candidates from COLMAP poses
    ├── create_clean_img_pose_colmap.py   filtered GS-SDF dataset (final method)
    └── ablations/                        window selection, enhancement, image-only removal
configs/
├── fast_livo2/                           FAST-LIVO2 configs for HILTI 2023, MIN3D, SuperLoc
└── gs_sdf/                               GS-SDF training configs
docs/workflow.md                          step-by-step commands for the full pipeline
figures/                                  figures in this README
thesis/                                   thesis PDF (in Chinese, English abstract on page 2)
```

### Quick start: frame filtering

Requires Python 3 with `opencv-python`, `numpy`, `pandas`, `pillow` and `tqdm`.

```bash
export GSSDF_DATA=/path/to/GS-SDF/data SCENE=cave01
python code/frame_filtering/quality_scoring_only.py
python code/frame_filtering/pose_anomaly_check.py
python code/frame_filtering/create_clean_img_pose_colmap.py   # writes ${SCENE}_colmap_clean_img_pose/
```

The data-adaptation scripts need ROS Noetic; MIN3D conversion also needs `livox_ros_driver` and `plyfile`, and SuperLoc remapping needs `opencv-contrib-python`. See [docs/workflow.md](docs/workflow.md) for the full pipeline, from raw data to GS-SDF training and evaluation.

Experiments ran on an NVIDIA RTX 4080 SUPER (32 GB vGPU) with a 12-vCPU Intel Xeon Platinum 8352V.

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
