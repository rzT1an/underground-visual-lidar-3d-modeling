# Running the pipeline

These are the steps used in the thesis, with machine-specific paths replaced by placeholders. Everything ran on Ubuntu 20.04 with ROS Noetic; GS-SDF was built following its own repository.

Three code bases are involved:

| Placeholder | What it is | Used for |
|---|---|---|
| `FASTLIVO2_WS` | Catkin workspace with the official [FAST-LIVO2](https://github.com/hku-mars/FAST-LIVO2) | Trajectories and point cloud maps for evaluation |
| `FL2M_WS` | Catkin workspace with the GS-SDF author's modified FAST-LIVO2 | Publishing the topics needed to record a GS-SDF input bag |
| `GSSDF_ROOT` | GS-SDF source folder | COLMAP conversion and training |

The modified FAST-LIVO2 is the `neural_mapping` branch:

```bash
git clone -b neural_mapping https://github.com/jianhengLiu/FAST-LIVO2.git fast_livo2_modified
```

## 0. Dataset-specific pre-processing

| Dataset | Step |
|---|---|
| HILTI 2023 underground | No conversion. FAST-LIVO2's HILTI 2022 configuration was adapted to the 2023 sensors: [`hilti23.yaml`](../configs/fast_livo2/hilti23.yaml), [`camera_fisheye_hilti23.yaml`](../configs/fast_livo2/camera_fisheye_hilti23.yaml) |
| MIN3D | `python code/data_adaptation/min3d_to_fullbag_custommsg.py /path/to/und1` |
| SuperLoc | `SUPERLOC_SEQ_DIR=/path/to/cave01 python code/data_adaptation/superloc_convert_mei_remap.py` |

Copy the files in `configs/fast_livo2/` into the `config/` (YAML) and `launch/` folders of both FAST-LIVO2 workspaces. Only the SuperLoc launch file is included here; the HILTI (`mapping_hesaixt32_hilti23.launch`) and MIN3D (`mapping_min3d_und1.launch`) launch files have the same structure and load the corresponding YAML files.

## 1. FAST-LIVO2 mapping

```bash
# Terminal 1
source /opt/ros/noetic/setup.bash
source $FASTLIVO2_WS/devel/setup.bash
roslaunch fast_livo mapping_superloc_cave.launch

# Terminal 2
source /opt/ros/noetic/setup.bash
rosbag play --clock cave01_pinhole_remap.bag -r 0.5
```

## 2. Record a GS-SDF-compatible bag

The modified FAST-LIVO2 runs with the same configuration files while the relevant topics are recorded:

```bash
# Terminal 1
source /opt/ros/noetic/setup.bash
roscore

# Terminal 2
source /opt/ros/noetic/setup.bash
source $FL2M_WS/devel/setup.bash
roslaunch fast_livo mapping_superloc_cave.launch

# Terminal 3
source /opt/ros/noetic/setup.bash
rosbag record \
  /aft_mapped_to_init_lidar \
  /aft_mapped_to_init_cam \
  /camera_1/image_pinhole \
  /cloud_registered_body \
  /tf /tf_static /path \
  -b 4096 -O cave01_fast.bag

# Terminal 4
source /opt/ros/noetic/setup.bash
rosbag play --clock cave01_pinhole_remap.bag -r 0.5
```

The image topic differs by dataset: `/origin_img/compressed` for HILTI, `/camera/image_raw` for MIN3D and `/camera_1/image_pinhole` for SuperLoc.

## 3. Convert to COLMAP format

This uses the conversion script that ships with GS-SDF:

```bash
cd $GSSDF_ROOT
python3 scripts/rosbag_convert/rosbag_to_colmap.py \
  --bag_path cave01_fast.bag \
  --image_topic /camera_1/image_pinhole \
  --image_pose_topic /aft_mapped_to_init_cam \
  --point_topic /cloud_registered_body \
  --point_pose_topic /aft_mapped_to_init_lidar \
  --output_dir data/cave01_colmap \
  --fx 450.0 --fy 450.0 --cx 320.0 --cy 240.0 \
  --width 640 --height 480 \
  --k1 0 --k2 0 --p1 0 --p2 0
```

Camera parameters per dataset:

| Dataset | Model | Size | fx, fy | cx, cy | Distortion |
|---|---|---|---|---|---|
| HILTI 2023 | Fisheye (`--distortion_model fisheye`) | 720 × 540 | 351.31400364193297, 351.4911744656785 | 367.8522793375995, 253.8402144980996 | k1 -0.03696737352869157, k2 -0.008917880497032812, k3 0.008912969593422046, k4 -0.0037685977496087313 |
| MIN3D | Pinhole, radtan | 640 × 480 | 503.68505, 502.86707 | 312.30166, 205.81746 | k1 -0.32509, k2 0.09180, p1 -0.00081, p2 -0.00502 |
| SuperLoc | Virtual pinhole | 640 × 480 | 450.0, 450.0 | 320.0, 240.0 | none |

## 4. Optional: abnormal-frame removal

```bash
export GSSDF_DATA=$GSSDF_ROOT/data SCENE=cave01
python code/frame_filtering/quality_scoring_only.py
python code/frame_filtering/pose_anomaly_check.py
python code/frame_filtering/create_clean_img_pose_colmap.py   # writes data/cave01_colmap_clean_img_pose
```

## 5. Train GS-SDF

Copy `configs/gs_sdf/*.yaml` into `$GSSDF_ROOT/config/colmap/`, then:

```bash
cd $GSSDF_ROOT/build
./neural_mapping_node train ../config/colmap/cave.yaml ../data/cave01_colmap
```

Training writes the mesh, renderings and the PSNR / SSIM / LPIPS log for the train and test splits.

## 6. Evaluation

**HILTI trajectories** use the official evaluation script:

```bash
git clone https://github.com/Hilti-Research/hilti-slam-challenge-2023.git
cd hilti-slam-challenge-2023/evaluation-2023
python3 evaluation.py <FAST-LIVO2 output>/lidar_poses.txt ../groundtruth_2023/site3_handheld_1.txt
```

**SuperLoc trajectories** use [evo](https://github.com/MichaelGrupp/evo). Both files need exactly eight columns per row, so trailing spaces are removed first:

```bash
awk 'NF>=8 {print $1, $2, $3, $4, $5, $6, $7, $8}' lidar_poses.txt > clean_poses.txt
awk 'NF>=8 && $1 ~ /^[0-9]/ {print $1, $2, $3, $4, $5, $6, $7, $8}' cave01_gt.txt > clean_gt.txt
evo_ape tum clean_gt.txt clean_poses.txt -a -p --save_plot ape_plot.png
```

**Geometric error** was computed in CloudCompare. For MIN3D and SuperLoc, each result was aligned to the official reference map (manual coarse alignment, then ICP) and cloud-to-cloud distances were computed; GS-SDF meshes were sampled to point clouds first. HILTI has no reference map, so FAST-LIVO2 points were compared with the GS-SDF mesh (cloud-to-mesh) as a consistency check.
