# 面试演示：Communications and Digital Media Specialist（Job ID 250755）

一个网页版幻灯片：打开后先选面试日期和时间解锁，然后像 PowerPoint 一样逐页播放，可以导出成可编辑的 .pptx。

## 目录

| 路径 | 作用 |
|---|---|
| `public/index.html` | 成品页面，Cloudflare 只需要托管 `public/` 这个文件夹 |
| `public/vendor/pptxgen.bundle.js` | 导出 PowerPoint 用的库（点“Download PowerPoint”时才加载） |
| `src/slides.html` | **幻灯片内容**，改内容只改这个文件，文件开头有写法说明 |
| `src/template.html` | 页面外壳：密码门、播放引擎、样式、图表、导出 |
| `deck.config.json` | 职位名、姓名、解锁时间、导出文件名、PPT 字体 |
| `build.mjs` | 把内容加密后合成 `public/index.html` |

## 解锁

- 在日历上选 **2026-12-16**，时间填 **11:00**，点 “View presentation”。
- 解锁值在 `deck.config.json` 的 `unlock`（格式 `2026-12-16T11:00`）。面试时间变了就改这里再重新 build。
- 幻灯片内容用这个时间做密钥加密（AES-256-GCM），页面源码里看不到明文。时间组合有限，能挡住随手打开的人，挡不住有心暴力尝试的人。
- 同一个标签页里解锁一次后刷新不用再输。

## 改内容

```
编辑 src/slides.html
node build.mjs          # Node 18 以上，不需要安装依赖
提交并推送 public/index.html（以及改过的 src 文件）
```

## 托管到 Cloudflare Pages

- Framework preset：None
- Build command：留空
- Build output directory：`public`

`public/_headers` 已经加了 `noindex`，搜索引擎不会收录。

**仓库请保持私有**：`src/slides.html` 是明文内容，`deck.config.json` 里有解锁时间。Cloudflare Pages 可以直接连私有仓库。

## 播放时的操作

| 操作 | 按键 |
|---|---|
| 下一步 / 下一页 | → ↓ 空格 回车 PageDown，或点击幻灯片 |
| 上一步 / 上一页 | ← ↑ PageUp Backspace |
| 跳到第 N 页 | 输入数字再按回车 |
| 第一页 / 最后一页 | Home / End |
| 全屏 | F |
| 全部幻灯片 | G（Esc 关闭） |

触屏上左右滑动翻页。网址后面的 `#7` 表示第 7 页。

## 导出

- **Download PowerPoint**：生成 16:9 的 .pptx。文字、色块都是可编辑的对象，图表是 PowerPoint 原生图表，`<aside class="notes">` 会进演讲者备注。
- PPT 里的字体默认用 Arial（每台电脑都有，版面不会跑）。想用 Raleway / Open Sans，把 `deck.config.json` 的 `pptxFonts` 改掉即可，但对方电脑没装这两个字体时会被替换。
- **Print or PDF**：浏览器打印，每页一张幻灯片，可以另存为 PDF。

## 样式

颜色和字体取自 Ontario Design System（Raleway Modified + Open Sans，灰阶、系统色、强调色）。没有使用 Ontario 的 logo 和字标，这是候选人自己的演示，不是政府官方页面。

## 第三方内容

- 字体：Raleway Modified、Open Sans（SIL Open Font License，见 `src/fonts/OFL.txt`），来自 `@ongov/ontario-design-system-global-styles`
- PptxGenJS 4.0.1（MIT，见 `public/vendor/pptxgenjs-LICENSE.txt`）
