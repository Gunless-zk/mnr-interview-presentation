# FireRanger 海报四页：页面和转场的交接说明

写给接手的助手。渲染图已经做好（`C:\Users\25750\Documents\mnr-cover-loop\mockups\match-cut`），这份说明讲怎么把它们放进演示稿、接上转场。请读完再动手。

## 1. 目标

演示稿第三部分改成连续的四页，海报从小屏幕一路“飞”到整页：

| 页（从 1 数） | `data-label` | 画面 | 从上一页进入 |
|---|---|---|---|
| 12 | `Part 3, a recruitment poster` | 标题页 | 普通擦除转场 |
| 13 | `The poster on a career hub` | 显示器渲染图，海报在屏幕右侧 | 普通擦除转场 |
| 14 | `The poster on a career board` | 公告栏渲染图，海报在中间 | **匹配转场**：海报从 13 页的屏幕里飞到这里的位置 |
| 15 | `FireRanger poster, three seconds at a career board` | 标注页（已上线） | **匹配转场**：海报从公告栏放大到标注页的 `.fr-stage` |

往回翻（← 键）时两段匹配转场要倒着放。第 16 页是致谢页（Thank you），保持不动。全套共 16 页。

## 2. 拿代码、构建、打开

- 仓库：`https://github.com/Gunless-zk/mnr-interview-presentation`（公开）
- 分支：**`poster-sequence`**。只在这个分支上改、推。
- **不要推 `main`。** `main` 一推，Cloudflare 就自动部署到面试用的线上地址。合并到 `main` 由 Claude 做。

```
git clone -b poster-sequence https://github.com/Gunless-zk/mnr-interview-presentation
cd mnr-interview-presentation
node build.mjs                      # 生成 public/index.html（Node 20 以上，不需要 npm install）
python -m http.server 8765 -d public   # 或任何静态服务器；必须用 http://localhost，不能直接双击打开
```

打开 `http://localhost:8765/`：
1. 点 **Next**。
2. 日历选 **2026 年 12 月 16 日**，时间填 **11 : 00**，选 **AM**，点 **View presentation**。（页面用这个值解密。）
   用 Playwright 自动解锁：`#gate-next` → `.day[data-date="2026-12-16"]` → `#cal-hour` 填 `11`、`#cal-minute` 填 `00`（AM 默认已选）→ `#cal-go`。
3. 跳页：浏览器控制台 `window.__deck.show(12)`（从 0 数，12 就是第 13 页，电脑那张）。也可以用底栏 “All slides”。

`src/portal/`、`src/feed/`、`src/aoda/` 不在仓库里，这是正常的：构建会保留 `public/` 里已有的 `.bin`。

## 3. 改哪些文件

| 文件 | 内容 |
|---|---|
| `src/slides.html` | 每页一个 `<section class="slide ...">`。12、13、14 页已有草稿（搜 `12a.`、`12b.`、`12c.` 注释），15 页搜 `12. FireRanger poster` |
| `src/template.html` | 全部样式和脚本。相关样式：`.ph-*`（标题页）、`.mk-*`（两张渲染图页）、`.fr-*`（标注页）。相关脚本：`show()`、`matchCut()`、`endMatch()`、`staticCopy()` |
| `src/img/poster/` | 图片。`slides.html` 里写 `@img/poster/xxx.webp`，构建时会换成实际路径 |
| `README.md` | 幻灯片表（现在 16 页），以及 “FireRanger 海报” 一节 |

其他页面不要动。页面上的文字全部用英文。

## 4. 放图

从 `match-cut\web\` 复制到 `src/img/poster/`：

| 文件 | 用在 |
|---|---|
| `hub-desk.webp`、`hub-desk-plate.webp` | 13 页 |
| `campus-board.webp`、`campus-board-plate.webp` | 14 页 |
| `fr-letter.webp` | 飞行图层；**同时替换 15 页 `.fr-stage` 里的海报**（现在用的是 `fr-letter.webp` 的旧版） |

三处海报必须是同一张图，否则落地时文字会跳。新渲染里的海报写了截止日期和 WFPAT1，旧版是 [CLOSING DATE] 和 WFX-FIT，所以 15 页的海报也要换成新的 `fr-letter.webp`。15 页 Distribution 行的 `fr-letter-s.webp` 小图也用新版重新缩一张（306 × 396）。

把 13、14 页的 `.mk-hit` 的 `style` 换成 `positions.json` 里的 `css` 值：

```
13 页  left:55.1797945%;top:17.5992780%;width:21.1044521%;height:57.5812274%
14 页  left:36.1729452%;top:12.2743682%;width:27.6541096%;height:75.4512635%
```

`.mk-shot` 的位置和大小不要改（`left:56px; top:96px; width:1168px; height:554px`），否则这些百分比全部失效。

建议 `.mk-shot` 里放两张图，底下是 plate（没有海报的空场景），上面是成品：

```html
<figure class="mk-shot">
  <img class="mk-plate" src="@img/poster/hub-desk-plate.webp" alt="">
  <img class="mk-final" src="@img/poster/hub-desk.webp" alt="（保留现在的长描述）">
  <i class="mk-hit" data-match="fr-poster" style="..."></i>
  <figcaption class="mk-cap">...</figcaption>
  <span class="mk-tag">Mockup · rendered</span>
</figure>
```

15 页的 `.fr-stage` 加上 `data-match="fr-poster"`。

## 5. 转场怎么做

### 现有的机制

- `show(i, atEnd)` 切页时先调用 `matchCut(prev, next, fwd, atEnd)`。它返回 `null` 就走普通擦除转场；返回 `{ run() }` 就走匹配转场：上一页留在下面（`.is-under`），下一页淡入（`.is-matched .is-matching .is-xfade`），然后调用 `run()`。
- 匹配转场的动画画在 `.mt` 里（`stage` 的子元素，盖在所有页上面）。结束时必须清理：`deck.match = m`，`m.done()` 里删掉 `.mt`、去掉两页的 `is-matching` / `is-under`。`show()` 一开始就会调用 `endMatch()`，快速连按 → 时靠这个收尾。
- 舞台按 `--scale` 缩放，坐标一律用幻灯片自己的 1280 × 720 像素。用 `offsetLeft/offsetTop` 一路加到 `.slide`（参考现有 `matchCut` 里的 `rel()`），不要直接用 `getBoundingClientRect()`（那是缩放后的屏幕像素，要除以 `deck.scale`）。

### 必须先改的地方

现在的 `matchCut()` 是专门为 9 → 10 页（`data-match="kv-phone"`，key visual 飞进手机）写的。它取上一页**第一个** `[data-match]`，然后直接按 kv-phone 的结构去找元素。草稿里 13、14 页已经有 `data-match="fr-poster"`，**现在从 14 页往回翻到 13 页会进到 kv-phone 的代码里报错**。

所以要把 `matchCut()` 拆成按名字分发：

```js
function matchCut(prev, next, fwd, atEnd) {
  if (!prev || prev === next || !prev.classList.contains('is-active') || reduced()) return null;
  if (Math.abs(deck.slides.indexOf(next) - deck.slides.indexOf(prev)) !== 1) return null;   // 只在相邻两页之间
  const a = $('[data-match]', prev), b = a && $(`[data-match="${a.dataset.match}"]`, next);
  if (!a || !b) return null;
  if (a.dataset.match === 'kv-phone') return kvPhoneCut(prev, next, fwd, atEnd, a, b);   // 原来的代码原样搬进去
  if (a.dataset.match === 'fr-poster') return posterCut(prev, next, fwd, a, b);
  return null;
}
```

9 → 10 页的转场必须保持原样，改完要回归测试。

### `posterCut` 的效果

1. 起点：上一页 `[data-match]` 元素的矩形。终点：下一页同名元素的矩形。都是 17:22 的比例（15 页 `.fr-stage` 是 428 × 554，也是 17:22）。
2. 在 `.mt` 里放一张 `fr-letter.webp`，从起点矩形移动到终点矩形。时长 950 ms，缓动 `cubic-bezier(.76,0,.24,1)`，和现有转场一致。
3. 飞行时两页都不显示自己的海报：
   - 13、14 页：`.slide.is-matching .mk-final{opacity:0}`，只露出 plate。
   - 15 页：`.slide.is-matching .fr-stage img{visibility:hidden}`。
4. 飞行图层带一点纸张的感觉：投影随飞行先变大再收回（起飞像被拿起、落地像贴回去），圆角 2 px。不要旋转、不要变形，比例全程不变。
5. 落地：飞行图层在最后约 150 ms 淡出，同时目标页的成品图（`.mk-final` 或 `.fr-stage img`）淡入。落地前后海报位置要像素对齐，不能跳。
6. 15 页通过匹配转场进入时，关掉 `.fr-stage` 自己的入场动画（`frin`），否则海报会再“展开”一次：`.slide.is-matched .fr-stage{animation:none}`。15 页其他的入场动画（扫描线、标注、竖线）照常。
7. 往回翻：同一个函数，起点终点对调。`prev()` 在 15 页第 0 步时才会翻页，那时没有高亮，直接飞回即可。
8. `reduced()`（系统开了减少动态效果）时返回 `null`，走普通转场。

`match-cut\preview.html` 和 `web\positions.js` 是 GPT 写的独立预览，可以参考它的时间和投影，但要按上面的机制接进演示稿，不要另起一套翻页逻辑。

## 6. 导出不能坏

底栏的 “Download PowerPoint” 和 “Print or PDF” 会把每页复制一份静态的（`staticCopy()`，加 `.static`），逐个元素转成 PowerPoint 形状。
- 静态副本里 `.mk-final` 要可见：`.static .mk-final{opacity:1!important}`，打印样式（`@media print`）里也加同样一条。
- `.mk-plate` 在导出时不要出现：给它加 `data-export="skip"`。
- `.mt` 飞行图层不在幻灯片里，不会被导出。

## 7. 文字

三页草稿里已有标题、说明和讲稿（`<aside class="notes">`），可以润色，但要短：整套讲稿已经接近 10 分钟上限，这三页合计不超过 25 秒，主要靠画面和转场带过。

- 不要说这是真实学校的网站；Career hub 是虚构的通用界面。
- 两张渲染图右下保留 “Mockup · rendered”。
- 不加任何新的标志。

## 8. 验收清单

全部在 `http://localhost` 上检查，至少 1440 × 900 和 1920 × 1080 两个窗口大小：

- [ ] 12 → 13 → 14 → 15 页往前翻：两段海报飞行连贯，落地不跳、不重影，前后各截一帧对比位置。
- [ ] 15 → 14 → 13 往回翻：倒放同样连贯。
- [ ] 快速连按 → 或 ←：不残留飞行图层，页面状态正确。
- [ ] 用 “All slides” 从别处直接跳到 14、15 页：走普通转场，不报错。
- [ ] 9 → 10 页、10 → 9 页的 key visual 转场和改之前一样。
- [ ] 15 页按 → 四步高亮、← 退回，正常。
- [ ] 全部 16 页控制台没有报错。
- [ ] Download PowerPoint：能下载，13、14 页是成品图，15 页海报是新版，没有多出的 plate 图。
- [ ] 减少动态效果（浏览器模拟 `prefers-reduced-motion: reduce`）：走普通转场。
- [ ] README 的幻灯片表更新为 16 页（12 标题、13 电脑、14 公告栏、15 标注、16 致谢）。

## 9. 交回

1. 提交并推到 `poster-sequence` 分支（提交说明写清改了什么）。没有推送权限的话，把改过的 `src/slides.html`、`src/template.html`、`README.md` 和新图片打包给 Zikang。
2. 一段话说明：改了什么、验收清单哪些通过、哪些没测。
3. Claude 会再跑一遍自己的检查（全部页面、解锁页、PowerPoint 导出、匹配转场逐帧），没问题再合并到 `main` 上线。
