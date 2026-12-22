# SonicCheck 线性图标体系（Modern Dark P0）

- 规格：24×24 viewBox，`fill="none"`，`stroke="currentColor"`，`stroke-width="1.7"`，
  圆头圆角（`stroke-linecap="round"` / `stroke-linejoin="round"`），共 **26 枚**。
- 许可证：**MIT**（全文见同目录 `LICENSE`）。
- 着色方式：Qt `QSvgRenderer` 不支持 CSS `currentColor`，运行时由
  `widgets/theme/icons.py` 读取 SVG 文本、把 `currentColor` 替换为 token 颜色后离屏渲染，
  不修改本目录源文件。

## 来源登记

| 图标文件 | 来源 |
| --- | --- |
| `wave.svg` `grid.svg` `stack.svg` `archive.svg` `spark.svg` `sliders.svg` `search.svg` `shield.svg` `alert.svg` `check.svg` `clock.svg` `folder.svg` `drive.svg` `cloud.svg` `arrow-right.svg` `plus.svg` `download.svg` `more.svg` `bell.svg` `note.svg` `refresh.svg` | 派生自本项目视觉方向演示原型 `docs/design/prototypes/SonicCheck_四套视觉方向演示.html` 的 `#modern` 内联 SVG sprite（21 枚），逐枚拆分为独立文件并统一 `stroke-width="1.7"` |
| `play.svg` `stop.svg` `trash.svg` `x.svg` `chevron-down.svg` | 为 SonicCheck 同风格补充（5 枚），24×24 线性、圆头圆角，与本套图标同一许可证 |

图标风格参照开源线性图标体系（Lucide / Phosphor 的 24px、1.5–2px 描边语言）；
本目录内文件不包含第三方项目源码文件。全部文件按 MIT 许可证随 SonicCheck 分发。