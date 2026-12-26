#!/usr/bin/env python3
"""Crop a signer with YOLO, then extract MediaPipe face, pose and hand landmarks."""

from __future__ import annotations

import argparse
import json
import math
import urllib.request
from pathlib import Path

import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
from ultralytics import YOLO


POSE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_lite/float16/latest/pose_landmarker_lite.task"
)
HAND_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/latest/hand_landmarker.task"
)
FACE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task"
)
CACHE_DIR = Path.home() / ".cache" / "text-to-sign" / "mediapipe"

# MediaPipe Face Landmarker mesh indices; the full mesh is also retained.
FACE_REGION_INDICES = {
    "left_eyebrow": [70, 63, 105, 66, 107], "right_eyebrow": [336, 296, 334, 293, 300],
    "left_eye_contour": [33, 160, 158, 133, 153, 144], "right_eye_contour": [362, 385, 387, 263, 373, 380],
    "left_iris": [468, 469, 470, 471, 472], "right_iris": [473, 474, 475, 476, 477],
    "nose_bridge_tip": [6, 197, 5, 4, 1], "left_cheek": [123, 116, 117, 118, 50, 101],
    "right_cheek": [352, 345, 346, 347, 280, 330],
    "mouth_outer": [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291],
    "mouth_inner": [78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308],
    "upper_lower_lip": [13, 14], "jawline_chin": [172, 136, 150, 149, 176, 152, 377, 400, 378, 365, 397],
}
FACE_BLENDSHAPE_GROUP_PREFIXES = {
    "brows": ("brow",), "eyes": ("eye",), "mouth_jaw": ("jaw", "mouth", "tongue"),
    "cheeks_nose": ("cheek", "nose"),
}


def get_model_file(filename: str, url: str) -> Path:
    """Download a MediaPipe task model once into the user's cache directory."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    destination = CACHE_DIR / filename
    if not destination.exists():
        print(f"Đang tải model MediaPipe: {filename}")
        urllib.request.urlretrieve(url, destination)
    return destination


def expanded_box(box, frame_width: int, frame_height: int, margin: float):
    """Add space around a YOLO box so hands near the body edge are less likely to be cut."""
    x1, y1, x2, y2 = box
    width = x2 - x1
    height = y2 - y1
    pad_x = width * margin
    pad_y = height * margin
    return (
        max(0, int(math.floor(x1 - pad_x))),
        max(0, int(math.floor(y1 - pad_y))),
        min(frame_width, int(math.ceil(x2 + pad_x))),
        min(frame_height, int(math.ceil(y2 + pad_y))),
    )


def point_dict(point, crop_box, frame_size):
    """Store crop-normalized coordinates and corresponding original-frame coordinates."""
    x1, y1, x2, y2 = crop_box
    frame_width, frame_height = frame_size
    item = {
        "x": float(point.x),
        "y": float(point.y),
        "z": float(point.z),
        "original_x": float((x1 + point.x * (x2 - x1)) / frame_width),
        "original_y": float((y1 + point.y * (y2 - y1)) / frame_height),
    }
    for attribute in ("visibility", "presence"):
        value = getattr(point, attribute, None)
        if value is not None:
            item[attribute] = float(value)
    return item


def serialize_result(pose_result, hand_result, crop_box, frame_size):
    pose = []
    pose_world = []
    if pose_result.pose_landmarks:
        pose = [point_dict(point, crop_box, frame_size)
                for point in pose_result.pose_landmarks[0]]
    if pose_result.pose_world_landmarks:
        pose_world = [
            {"x": float(p.x), "y": float(p.y), "z": float(p.z)}
            for p in pose_result.pose_world_landmarks[0]
        ]

    hands = []
    handedness_groups = getattr(hand_result, "handedness", []) or []
    world_groups = getattr(hand_result, "hand_world_landmarks", []) or []
    for index, landmarks in enumerate(hand_result.hand_landmarks or []):
        categories = handedness_groups[index] if index < len(handedness_groups) else []
        handedness = None
        if categories:
            category = categories[0]
            handedness = {
                "label": getattr(category, "category_name", None),
                "score": float(category.score) if getattr(category, "score", None) is not None else None,
            }
        world = world_groups[index] if index < len(world_groups) else []
        hands.append({
            "handedness": handedness,
            "landmarks": [point_dict(p, crop_box, frame_size) for p in landmarks],
            "world_landmarks": [
                {"x": float(p.x), "y": float(p.y), "z": float(p.z)} for p in world
            ],
        })
    return {"pose": pose, "pose_world": pose_world, "hands": hands}


def serialize_face_result(face_result, crop_box, frame_size):
    """Serialize the face mesh, named areas, expression scores and head matrix."""
    faces = []
    blendshape_groups = {name: {} for name in FACE_BLENDSHAPE_GROUP_PREFIXES}
    blendshape_faces = face_result.face_blendshapes or []
    for face_index, landmarks in enumerate(face_result.face_landmarks or []):
        mesh = [point_dict(point, crop_box, frame_size) for point in landmarks]
        regions = {name: [mesh[i] for i in indices if i < len(mesh)]
                   for name, indices in FACE_REGION_INDICES.items()}
        faces.append({"landmarks": mesh, "regions": regions})
        categories = blendshape_faces[face_index] if face_index < len(blendshape_faces) else []
        for category in categories:
            name = getattr(category, "category_name", None) or str(getattr(category, "index", "unknown"))
            for group, prefixes in FACE_BLENDSHAPE_GROUP_PREFIXES.items():
                if name.lower().startswith(prefixes):
                    blendshape_groups[group][name] = float(category.score)
    matrices = [m.tolist() if hasattr(m, "tolist") else m
                for m in (face_result.facial_transformation_matrixes or [])]
    return {"faces": faces, "blendshapes": blendshape_groups,
            "facial_transformation_matrices": matrices}


def main():
    parser = argparse.ArgumentParser(
        description="Crop the signer with YOLO and extract face/pose/hand landmarks with MediaPipe."
    )
    parser.add_argument("video", type=Path, help="Đường dẫn video đầu vào")
    parser.add_argument(
        "--output", type=Path,
        help="Thư mục kết quả (mặc định: runs/landmarks/<tên-video>)",
    )
    parser.add_argument("--yolo-model", default="yolo26n.pt", help="Model YOLO phát hiện người")
    parser.add_argument(
        "--margin", type=float, default=0.25,
        help="Tỷ lệ nới rộng quanh bbox (mặc định 0.25); tăng nếu crop mất bàn tay",
    )
    parser.add_argument(
        "--max-frames", type=int, default=0,
        help="Chỉ xử lý N frame đầu để thử nhanh; 0 nghĩa là xử lý toàn bộ",
    )
    args = parser.parse_args()

    video_path = args.video.expanduser().resolve()
    if not video_path.is_file():
        parser.error(f"Không tìm thấy video: {video_path}")
    if args.margin < 0:
        parser.error("--margin phải lớn hơn hoặc bằng 0")

    output_dir = args.output or (Path("runs/landmarks") / video_path.stem)
    output_dir = output_dir.expanduser().resolve()
    crops_dir = output_dir / "crops"
    crops_dir.mkdir(parents=True, exist_ok=True)

    pose_model = get_model_file("pose_landmarker_lite.task", POSE_MODEL_URL)
    hand_model = get_model_file("hand_landmarker.task", HAND_MODEL_URL)
    face_model = get_model_file("face_landmarker.task", FACE_MODEL_URL)
    yolo = YOLO(args.yolo_model)  # Ultralytics downloads the weights if needed.

    capture = cv2.VideoCapture(str(video_path))
    if not capture.isOpened():
        raise RuntimeError(f"Không mở được video: {video_path}")

    fps = capture.get(cv2.CAP_PROP_FPS)
    if not math.isfinite(fps) or fps <= 0:
        fps = 30.0
    total_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    if total_frames <= 0:
        total_frames = None
    pose_options = vision.PoseLandmarkerOptions(
        base_options=python.BaseOptions(model_asset_path=str(pose_model)),
        running_mode=vision.RunningMode.VIDEO,
        num_poses=1,
        output_segmentation_masks=False,
    )
    hand_options = vision.HandLandmarkerOptions(
        base_options=python.BaseOptions(model_asset_path=str(hand_model)),
        running_mode=vision.RunningMode.VIDEO,
        num_hands=2,
    )
    face_options = vision.FaceLandmarkerOptions(
        base_options=python.BaseOptions(model_asset_path=str(face_model)),
        running_mode=vision.RunningMode.VIDEO,
        num_faces=1,
        output_face_blendshapes=True,
        output_facial_transformation_matrixes=True,
    )

    records = []
    last_person_box = None
    chosen_track_id = None
    frame_index = 0
    frame_width = frame_height = 0
    try:
        with vision.PoseLandmarker.create_from_options(pose_options) as pose_detector, \
             vision.HandLandmarker.create_from_options(hand_options) as hand_detector, \
             vision.FaceLandmarker.create_from_options(face_options) as face_detector:
            while True:
                ok, frame = capture.read()
                if not ok or (args.max_frames and frame_index >= args.max_frames):
                    break

                frame_height, frame_width = frame.shape[:2]
                result = yolo.track(
                    frame,
                    persist=True,
                    classes=[0],  # COCO class 0 is person.
                    tracker="bytetrack.yaml",
                    verbose=False,
                )[0]

                selected_box = None
                detected_this_frame = result.boxes is not None and len(result.boxes) > 0
                if detected_this_frame:
                    boxes = result.boxes.xyxy.cpu().tolist()
                    ids = result.boxes.id
                    track_ids = ids.int().cpu().tolist() if ids is not None else [None] * len(boxes)
                    candidates = list(zip(boxes, track_ids))
                    if chosen_track_id is not None:
                        selected = [item for item in candidates if item[1] == chosen_track_id]
                        if selected:
                            selected_box = selected[0][0]
                    if selected_box is None:
                        selected_box, selected_id = max(
                            candidates,
                            key=lambda item: max(0, item[0][2] - item[0][0])
                            * max(0, item[0][3] - item[0][1]),
                        )
                        if chosen_track_id is None:
                            chosen_track_id = selected_id
                    last_person_box = selected_box
                else:
                    selected_box = last_person_box

                timestamp_ms = round(frame_index * 1000 / fps)
                record = {
                    "frame": frame_index,
                    "timestamp_ms": timestamp_ms,
                    "person_detected": bool(detected_this_frame and selected_box is not None),
                    "track_id": chosen_track_id,
                    "crop_file": None,
                    "landmarks": None,
                }

                if selected_box is not None:
                    crop_box = expanded_box(
                        selected_box, frame_width, frame_height, args.margin
                    )
                    x1, y1, x2, y2 = crop_box
                    crop = frame[y1:y2, x1:x2]
                    if crop.size:
                        crop_name = f"frame_{frame_index:06d}.jpg"
                        cv2.imwrite(str(crops_dir / crop_name), crop)
                        rgb_crop = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
                        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_crop)
                        pose_result = pose_detector.detect_for_video(mp_image, timestamp_ms)
                        hand_result = hand_detector.detect_for_video(mp_image, timestamp_ms)
                        face_result = face_detector.detect_for_video(mp_image, timestamp_ms)
                        record["crop_file"] = f"crops/{crop_name}"
                        record["crop_box_xyxy"] = [x1, y1, x2, y2]
                        record["landmarks"] = serialize_result(
                            pose_result, hand_result, crop_box, (frame_width, frame_height)
                        )
                        record["landmarks"]["face"] = serialize_face_result(
                            face_result, crop_box, (frame_width, frame_height)
                        )

                records.append(record)
                frame_index += 1
                if frame_index % 30 == 0:
                    suffix = f"/{total_frames}" if total_frames else ""
                    print(f"Đã xử lý {frame_index}{suffix} frame")
    finally:
        capture.release()

    output_path = output_dir / "landmarks.json"
    with output_path.open("w", encoding="utf-8") as file:
        json.dump({
            "source_video": str(video_path),
            "fps": fps,
            "frame_size": {"width": frame_width, "height": frame_height},
            "frame_count_processed": len(records),
            "coordinate_note": (
                "x/y là tọa độ chuẩn hóa theo crop; original_x/original_y là tọa độ "
                "chuẩn hóa theo frame gốc. z và world_landmarks do MediaPipe ước lượng. "
                "face.landmarks chứa mesh mặt, face.regions là các nhóm điểm, blendshapes "
                "là điểm biểu cảm và facial_transformation_matrices ước lượng tư thế đầu."
            ),
            "frames": records,
        }, file, ensure_ascii=False, indent=2)

    print(f"Hoàn tất: {len(records)} frame")
    print(f"Video crop: {crops_dir}")
    print(f"Landmark JSON: {output_path}")


if __name__ == "__main__":
    main()
