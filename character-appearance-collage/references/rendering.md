# 候选审图与等比排版脚本

技能提供两个确定性 Python 脚本（均需 Python 3.10+ 与 Pillow 10.1+）：
1. `scripts/make_contact_sheet.py`：在最终拼图前，为每个分镜汇总多张正脸单人候选原图，输出带清晰编号与像素尺寸的候选总览图，方便用户逐格挑选。
2. `scripts/render_collage.py`：根据用户选定的最终清单 JSON，确定性合成高清拼图与手机分享预览图。

---

## 一、生成分镜候选总览图（供用户挑选）

```powershell
python <skill目录>/scripts/make_contact_sheet.py work/candidates_manifest.json work/candidates_review.jpg
```

清单示例（多场景作品默认放 10–12 张分桶候选，即首段 + 中间 8–10 桶 + 末段；少片段客串保底 ≥ 4 张）：

```json
{
  "thumb_width": 360,
  "thumb_height": 200,
  "slots": [
    {
      "id": "01",
      "title": "2011 Captain America",
      "candidates": [
        {"image": "candidates/01_A.jpg", "note": "正脸军装"},
        {"image": "candidates/01_B.jpg", "note": "正脸战服"},
        {"image": "candidates/01_C.jpg", "note": "微侧单人"},
        {"image": "candidates/01_D.jpg", "note": "特写正脸"}
      ]
    }
  ]
}
```

脚本会在每张候选缩略图左上角自动标注 `01-A (1920x800)` 等编号与真实像素尺寸，便于用户直接回复（如「01 选 B、02 选 A……」）确定最终选帧。

---

## 二、合成最终拼图

```powershell
python <skill目录>/scripts/render_collage.py work/collage.json outputs/character.png --preview outputs/character.jpg
```

把素材放在工作目录，从清单所在目录写相对路径。维持 `tiles` 的顺序，按行排版。

```json
{
  "tile_width": 1200,
  "tile_height": 600,
  "odd_layout": "middle_three",
  "compact_height_ratio": 0.80,
  "tiles": [
    {
      "image": "film-01.jpg",
      "logo": "film-01-logo.png",
      "crop": [96, 25, 1696, 825],
      "logo_width": 0.40
    },
    {
      "image": "season-01.jpg",
      "logo": "series-logo.png",
      "anchor": [0.70, 0.25],
      "label": "SEASON 1"
    }
  ]
}
```

### 参数说明

- `tile_width`、`tile_height`：常规两列格的输出像素，默认 `1200 × 600`（2∶1）。大部分照片应保持此统一尺寸。
- `layout_mode`：可选 `"grid"`（默认常规拼图）或 `"mobile_portrait"`（**9∶16 手机竖屏满屏排版**，默认画布 `canvas_width: 1440`、`canvas_height: 2560`，无黑边铺满全屏）：
  - 1–5 格自动采用单列等大满宽竖排（如 3 格 `1×3`、4 格 `1×4`、5 格 `1×5`），每格画面大而清晰；
  - 偶数 ≥ 6 格自动采用两列满屏竖排（如 6 格 `2×3`、8 格 `2×4`、10 格 `2×5`）；
  - 奇数 ≥ 7 格自动在正中间嵌入三格行（如 9 格 `2-3-2-2`、11 格 `2-2-3-2-2`、13 格 `2-2-3-2-2-2`）并精确铺满 9∶16 整屏高度。
- `odd_layout`：总格数为奇数时的排版策略，默认 `"middle_three"`：
  - `"middle_three"`（默认）：将需要缩小的三格行放在**拼图中间位置**，确保首尾（尤其是最新/压轴作品）保持常规大格尺寸。例如：
    - 7 格 → `2 - 3 - 2`
    - 9 格 → `2 - 3 - 2 - 2`
    - 11 格 → `2 - 2 - 3 - 2 - 2`
    - 13 格 → `2 - 2 - 3 - 2 - 2 - 2`
    - 5 格 → `3 - 2`（保住压轴两格为常规大格）
  - 可选 `compact_row`（从 0 开始的行号）手动指定三格行落在哪一行（例如 9 格想排 `2 - 2 - 3 - 2` 时设 `"compact_row": 2`）。
  - `"wide"`：末行放一张满宽横幅格（适合单图或宽景不切头肩的画面）。
  - `"bottom_three"`（兼容旧字段 `last_row: "three"`）：将三格行放在最后一行（一般不推荐，避免压轴作品变小落在角落）。
- `compact_height_ratio`：三格行高度与常规格高度之比，默认 `0.80`（即常规格 600px 高时，三格行为 `800 × 480`），视觉头身比更接近常规格，不显得过小；如需严格 2∶1 可设为 `0.6667`。
- `crop`：原始素材的像素边界 `[left, top, right, bottom]`（在应用 EXIF 方向之后计算）。常规格建议按 2∶1 预裁，三格行建议按对应宽高比（默认约 5∶3）预裁，留意保留完整正脸与头肩。
- `anchor`：自动裁切焦点 `[x, y]`（0 到 1，默认居中）。0 优先保留左边或顶边，1 优先保留右边或底边。
- `logo_width`：字标占**当前单格实际宽度**的比例，默认 `0.40`（三格行中会自动按 800px 宽度等比缩小，不会显得过大）。默认在右下角，必要时设 `logo_side: "left"`。无字标文件时传入 `title`；剧集季数传入 `label`；非拉丁文本在顶层传 `font`。
- `--preview`：默认缩到最长边 1800 像素，只缩小原尺寸，可通过 `--preview-edge` 调整。

脚本不识别人脸，也不判断素材与片名是否匹配。输出图必须人工审看，并将实际采用的来源另存为 Markdown。
