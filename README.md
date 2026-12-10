# 面试演示：Communications and Digital Media Specialist（Job ID 250755）

一个网页版幻灯片：打开后先选面试日期和时间解锁，然后像 PowerPoint 一样逐页播放，可以导出成可编辑的 .pptx。

## 目录

| 路径 | 作用 |
|---|---|
| `public/index.html` | 成品页面，Cloudflare 只托管 `public/` 这个文件夹 |
| `src/partials/` | 生成的图（目前只有第 4 页的地图），构建时并入幻灯片 |
| `tools/` | 生成这些图的脚本（封面的 Blender 循环动画、第 4 页的地图、第 9 页的示意图、FireRanger 海报） |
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

## 托管：Cloudflare Worker，推送即部署

- 地址：https://mnr-interview-presentation.jasondengzikang.workers.dev
- Worker 名称：`mnr-interview-presentation`，只托管 `public/` 这个文件夹，没有服务端代码。
- 仓库已经接到 Workers Builds：**推到 `main` 后 Cloudflare 自动部署**，一般一分钟内生效，不需要手动上传。
- Cloudflare 上的部署命令是 `npx cf@1.0.0 deploy ./public`（版本写死，避免工具升级后部署行为变化；Build command 留空，因为 `public/index.html` 是随仓库提交的成品）。
- 想在本机手动部署：`npm run deploy`（需要先 `npx cf@1.0.0 auth login`）。
- 以后要换成自己的域名：Cloudflare 后台 → Workers & Pages → `mnr-interview-presentation` → Settings → Domains & Routes → Add → Custom domain。

`public/_headers` 已经加了 `noindex`，搜索引擎不会收录。

**仓库请保持私有**：`src/slides.html` 是明文内容，`deck.config.json` 里有解锁时间，仓库公开的话日期密码就形同虚设。Workers Builds 可以直接连私有仓库。

## 播放时的操作

| 操作 | 按键 |
|---|---|
| 下一步 / 下一页 | → ↓ 空格 回车 PageDown，或点击幻灯片 |
| 上一步 / 上一页 | ← ↑ PageUp Backspace |
| 跳到第 N 页 | 输入数字再按回车 |
| 第一页 / 最后一页 | Home / End |
| 全屏 | F |
| 全部幻灯片 | G（Esc 关闭） |
| 放大镜（有放大镜按钮的页面） | Z |
| 播放 / 暂停影片（有影片的页面） | P |
| 放大 / 缩小 portal 窗口（第 4 页） | B |

触屏上左右滑动翻页。网址后面的 `#7` 表示第 7 页。

## 导出

- **Download PowerPoint**：生成 16:9 的 .pptx。文字、色块都是可编辑的对象，图表是 PowerPoint 原生图表，`<aside class="notes">` 会进演讲者备注。
- PPT 里的字体默认用 Arial（每台电脑都有，版面不会跑）。想换成别的字体，改 `deck.config.json` 的 `pptxFonts`，但对方电脑没装时会被替换。
- **Print or PDF**：浏览器打印，每页一张幻灯片，可以另存为 PDF。

## 样式和动效

- 网格：除封面外每一页都用同一套位置。小标题在 92，标题（42px，两行）在 120；左栏 56 到 516（宽 460）；右侧面板 540 到 1224、上边 96、下边 650。左栏装满整个高度的页面，最后一样东西（Made with、Published on 等）立在 650 这条线上。About me 的照片例外（宽 372，靠右）。
- 小标题统一写成 “Part N · 作品 · 这一页的位置”，例如 “Part 1 · Ontario Wood · 2 of 4, inside the portal”。
- 幻灯片上的字不用灰色：全部是黑色（深色底上是白色），只有红橙色的强调和 “To confirm” 标签例外。做法是在 `.slide` 上把 `--ink-2`、`--mut` 指到 `--ink`，把 `--on-dark`、`--dark-2` 指到白色；幻灯片外面的界面（解锁页、底栏、总览）不受影响。新写样式时文字颜色继续用这几个变量，不要写死灰色。

- 全部用 Inter 字体，灰阶配色：近黑、白和几档灰，外加一个火警方向的红橙色点缀，只用在小标记上（每页的小圆点、路线上海报那一站、翻页的细边、进度条）。细线、圆点、小标签，标题前半黑、后半灰，留白多。
- 四个部分串成一条线：封面底部是一条“路线”，每页右上角是它的缩小版，01 到 04 依次排开，最后一站（新做的海报）用红橙色圆点。
- 招聘海报那一页单独按 Ontario 的视觉规范做。
- 动效：解锁时黑色圆形铺满再打开；翻页是一道细边扫过，下一页紧跟着展开；标题逐词升起；封面作品卡片飞入后缓慢漂浮；路线从左到右画出，圆点依次出现。
- 所有入场动效只在当前页播放，静止状态就是完成状态，所以导出的 PPT、PDF 和缩略图都是完整画面。系统开了“减少动态效果”时动效自动关闭。

## 目前的页面（12 页）

讲稿和每页的时间在排练计时器里（全部 12 页，计划 6:19，上限 10:00）。

Ontario Wood 这部分的讲法：我设计并开发了 partner portal；portal 里面有 catalogue 和 brand film；portal 之外还有社媒。

| # | 页面 | 会动的地方 |
| --- | --- | --- |
| 1 | Cover | 文字后面是一段 Blender 做的循环动画（解锁页也是它）：等高线画出的一片山，中央山顶一个火橙色标记，线条从山顶往下流，镜头绕着山转。进入时画面从山顶的标记向外打开。原来的作品卡片拿掉了 |
| 2 | About me | 标题第一行在 Hi, / Bonjour, / 你好， 之间切换；底部是一条经历线 |
| 3 | Ontario Wood, and how I work（Part 1 的 intro） | 标题旁边是一句话介绍和职位；左边五行（Take initiative、Research、Propose、Present、Build：序号、名称、一行说明），高度和右边两行两列的作品小图对齐；小图上有名称标签，点任意一张跳到那一页。这一页没有分步 |
| 4 | The partner portal | 右边的浏览器窗口里是真的在运行的 portal：选语言、滚动、翻 catalogue、搜地图都可以。窗口栏右侧两个按钮：重新开始、放大 / 缩小（也可以按 B） |
| 5 | Point-of-sale catalogue（portal 里面，1/2） | 新旧对比（可拖动），另有整本翻页视图；放大镜（Z） |
| 6 | Brand guidelines film（portal 里面，2/2） | 默认暂停在一张剧照上，点画面（或按 P）播放 14 秒带声音的片段；按 → 或点影片下方那一栏，展开 DaVinci Resolve 的剪辑时间线（13 条视频轨、88 个片段、23 个标记），鼠标指到片段上显示名称 |
| 7 | Social posts in plain language（portal 之外） | 左边：发帖流程（Draft → Review → Accessibility check → Approval → Publish），无障碍检查那一站下面展开 AODA 的六项；右边：帖子墙四列反向滚动，点任意一张会把它拆成三个图层（见下）。这一页没有分步 |
| 8 | Arknights, in Traditional Chinese（Part 2 的 intro） | 版式和第 3 页相同：左边五行（Listen、Measure、Coordinate、Produce，来自简历，加一行指向下一页），右边四张素材图。一步：点击（或按 →），深色的作品墙从四张图的位置铺开到整页，四张图飞到下面一排，上面再进来三张（`src/img/hg/gl-*.webp`）；点任何一张放大，再点一下缩回；← 收起。导出的 PPT 和 PDF 只有作品墙打开之前的样子 |
| 9 | One key visual, from sketch to final | 左边：竖着的流程四站（Sketch → Base art → Rough layout → Final），当前一站在白卡片上。右边：画框里依次是三张设计工具画布的示意图（草图和各团队评论、选底图、嵌字和间距），第四步擦到成稿 KV；第五次按 →（或点图）画框展开成整张 KV |
| 10 | Arknights posts, in the feed | 左边：三类图文贴（Gameplay explainer、Event announcement、Character showcase）。中间：手机里是 Facebook 页面模块，能滚动、点图放大。右边：手机里当前这条帖子的英文和它的几张图。按 → 走三类（两步），手机滚到那条帖子 |
| 11 | An event campaign, first post to a full room（Part 3，Frontier Messenger，只有这一页） | 左边：五行（Product、Audience、Demographics、Technology、Distribution，年龄段还标着 To confirm）。右边：三张活动照片和三个结果（约 500 人、200K+ 曝光、400+ 报名和订单，来自简历） |
| 12 | Thank you | 深色底、等高线背景和路线，三站都走过了；catalogue 封面和 KV 两张卡片飞入 |

导出的 PPT 和 PDF 里，这些都是静止的完成画面（标题固定为 Hi,，portal 是首屏的截图，帖子墙是 6 张的网格，影片是剧照加展开的剪辑时间线，第 9 页是半屏的 KV，第 10 页是 feed 的最上面两条）。

## 解锁页和封面的循环动画（Blender）

解锁页（输入日期时间之前）和封面后面是同一段用 Blender 做的循环动画（2026-12-10，参考的是 Zikang 给的一段 Blender 教程录屏：等高线山体、点阵地面、山顶标记、镜头环绕、景深）。颜色跟着演示：深色底 #0C0C0C、纸白色的线、火橙色只用在中央山顶的标记和最上面刚出现的那几条线。

**场景**（`tools/cover-loop/make.py`，不依赖任何插件和外部素材）：

- 中央一座山，周围一圈圈小山，全部用等高线画出来（材质按高度取小数，线宽按坡度修正，每四条一条粗线）；山体是 numpy 噪声算出来的高度场。
- 地面是三角网格排列的小圆点，加四圈距离环，第二圈上每 5° 一个刻度；每座山在地面以下有一份倒置的副本当倒影。
- 山顶是一个始终朝向镜头的加号、一个圆环、一个向外扩散的脉冲环。
- 一道光波从山顶出发，扫过整片地面，经过的线和点会变亮；空中有缓慢上升的微粒。
- 镜头绕着中央的山一直转，带景深和运动模糊；辉光在合成器里（Glare / Bloom）。

**为什么能无缝循环**：整个场景每转 120° 重复一次（中央的山本身做成三重对称，周围的山、微粒各复制三份，点阵是三角网格），所以镜头一个循环正好转 120°；线条正好往下走 12 个间距（粗线每 4 条一条，也对得上）；光波和脉冲环每出现一条粗线跳一次，一个循环 3 次；微粒正好上升一个自身图案的高度。一个循环 14 秒（24 帧/秒，336 帧）。

**怎么渲**：

```
pip install bpy                                   # Blender 5.x 的 Python 模块；或者用装好的 Blender：blender -b -P tools/cover-loop/make.py -- <参数>
python3 tools/cover-loop/make.py <输出文件夹> --blend --frames 1-336 --size 1920x1080 --spp 192 --noise 0.015 --gpu
sh tools/cover-loop/encode.sh <输出文件夹> [crf]    # 生成 public/media/cover-loop.mp4、public/media/cover-loop.jpg（解锁页的首帧）和 src/img/cover-loop.webp（封面的首帧）；crf 默认 27
node build.mjs
```

- 现在线上的这一段：1920×1080、14 秒、336 帧，H.264（crf 27）3.1 MB。
- `--still 1,93` 只渲几帧看效果，`--light` 用粗一点的网格，`--where` 打印山顶落在画面的哪里，`--noblur` 关掉运动模糊。云端两核 CPU 上 720p 每帧约 10 秒；RTX 3080 上 1080p 每帧 0.7 秒。
- 脚本搭场景时不用任何 operator、也不改偏好设置，所以也能在一个开着的 Blender 里直接跑：`build(scene)` 加 `setup_render(scene, size=(1920, 1080), spp=192, noise=0.015, gpu=True)`，再 `render_frames(scene, 文件夹, 帧列表)`。2026-12-10 就是这样通过 Blender 的 MCP 连接在 Zikang 的电脑上搭的，工程和帧在 `文档\mnr-cover-loop`（`cover-loop.blend`、`frames\`）。
- 在 Blender 里可以直接改：材质 Contour lines、相机、`Camera arm` 的转动、View Layer 上的四个自定义属性（`flow`、`wave`、`wave_amp`、`pulse`）。山的形状和位置在脚本里。

**幻灯片这边**：

- 解锁页：`.gate-loop` 铺满整个页面，视频左右镜像（山在左边、标题下面），放大 1.1 倍，贴着页面顶边放（`object-position:50% 0`），这样窗口又宽又矮时山顶标记也不会顶到标题。标题在左上，三项信息在左下，日期卡片浮在右边；原来左下那句说明拿掉了（卡片里已经有同样的提示）。视频加载前显示 `cover-loop.jpg`；解锁后暂停。
  - 压暗：顶部和右侧按比例，底部按像素（最下面 112px 几乎全暗，到 210px 淡出），因为它是给左下那三项信息垫底的；窗口矮的时候山脚会在信息后面淡出。
  - 窗口高度不到 710px 的笔记本上，日历卡片换成小一号（宽 340px），整页不用滚动。
  - 手机和平板竖屏（宽度 ≤ 900px）：动画只占最上面一段（高 680px），标题和三项信息之间固定留 206px，山顶和标记从那里露出来，往下淡出到纯色。
- 封面：`.cv-loop` 里先放第 1 帧的图，视频开始播放后盖在上面；离开封面时暂停。左侧、底部、顶部压暗，保证标题、姓名和路线清楚。进入时用圆形裁切从山顶标记（928, 196）向外打开；山顶在画面里的位置如果变了，要改 `@keyframes cvopen` 里的坐标。原来封面上的作品卡片拿掉了。
- 系统开了“减少动态效果”时两处都不播放，只显示第 1 帧；导出的 PPT 和 PDF 里封面是第 1 帧。PPT 没法带 CSS 的渐变，所以导出时把压暗直接画进那张图（`coverShade()`，和 `.cv-loop::after` 是同一组数值，要改两处一起改）。两张首帧图都是 1920 宽。
- 视频不加密（`public/media/`），因为解锁之前就要播放；它只是这段动画，不含任何作品内容。

## 第 4 页的 partner portal

- portal 是一个独立的网页，不在 `index.html` 里。`node tools/prepare-portal.mjs <portal 的 .html 文件>` 把它复制成 `src/portal/portal.html`，然后 `node build.mjs` 用解锁时间把它加密成 `public/portal.bin`。幻灯片解锁后才会去取这个文件并解密，放进一个隔离的框里运行。
- **`src/portal/` 不进仓库**（见 `.gitignore`），仓库里只有加密后的 `portal.bin`。换了 portal 版本，或者改了 `deck.config.json` 里的解锁时间，都要重新跑上面两条命令。
- 复制时做了两处改动，portal 的样子和功能没变：品牌影片的地址（内部 SharePoint 上的文件，需要政府账号）换成了演示用的 14 秒片段；点外部链接会开新标签页，不会把 portal 换掉。
- 在 portal 里点过之后，键盘输入归 portal（方向键是滚动它）。把鼠标移出窗口，方向键就回到翻页。

## 第 6 页的剪辑时间线

`src/partials/film-edit.html` 是生成出来的：`node tools/build-film-edit.mjs <作品集仓库路径>`。
它读作品集仓库里的 `mnrTimeline.ts`（从 DaVinci Resolve 工程导出的时间线数据），画出每条轨道、每个片段、标记和音乐波形。
影片片段是 `public/media/brand-film-excerpt.mp4`（全片 0:52 到 1:06，带声音）。

## 两页 intro（第 3、8 页）

两页用同一套版式（`.io-*`）：左栏（`.io-l`）是标题和五行（`dl.kvs.io-rows`，和 About me 的信息行同一种样式，行首是序号）；右边上面是一句话和职位（`.io-side`），下面是四张小图两行两列（`.io-works`）。五行的高度和图片对齐：第一条线在第一排图的上边，最后一条线在第二排图的下边（`.io-rows` 的 `top:161.5px` 是按图片尺寸算出来的，改了图片大小或间距要一起改）。

- 第 3 页的小图是按钮：`data-go="那一页的 data-label"`，点了跳到那一页，页面顺序变了也不用改。四张小图在 `src/img/th-portal.jpg`、`th-cat.jpg`、`th-film.jpg`、`th-social.jpg`（640×360），都是从这套幻灯片已有的图裁出来或拼出来的。
- 第 8 页的小图是 `src/img/hg-1.jpg` 到 `hg-4.jpg`。
- 之前的 Overview 页已经去掉。`src/img/th-ow.jpg`（四枚刺绣徽章的渲染图）、`th-hg.jpg`、`th-fm.jpg` 现在没有页面在用，文件还留着；徽章图用 `tools/patch-still/` 重新渲染（`index.html` 旁边需要 `three` 和 `models` 两个链接，再起一个本地静态服务器）。

## 信息表行标题上的小图标

五行信息表（Product、Audience、Demographics、Technology、Distribution）每组作品只出现一次，放在 intro 之后的第一页：Ontario Wood 是第 4 页（partner portal）。Arknights 这一组现在没有五行表（见第 9 页的说明）。
它后面的两页（第 5、6 页）左栏换成更简单的三样：一句话、三个数字（`.figs`）、用了什么软件（`.made`）。第 7 页左栏是发帖流程（`.fw`）和 AODA 六项检查（`.ac`）。

五个行标题前面各有一个会动的小图标，取自 `Partner-Portal-Icon-Motion.html`。
页面出现时从上到下各播一次，鼠标移到那一行再播一次。图标和动效规则都在 `src/template.html` 里（`<template id="kv-icons">` 和它上面的样式），行标题只要写这五个名字之一就会自动带上。

## 社媒页（第 7 页）的版式

- **左栏和右边面板等高**：左栏第一行的大写字母顶端和面板上沿齐平（左栏 `top:92px`，面板 `top:96px`，第 4 到 7 页共用），最后一行 “Published on” 的底边和面板下沿齐平（`.pd-l--fill`）。中间两段空白相等。
- **流程线**：和下面的卡片同宽。第一个点在左边距上，最后一个点在卡片右沿上，五个点等距；红点正好在中线，往下的短线落在卡片两栏之间。
- **字号**只用四档：小标签 13.5（眉题、“How a post goes out”、“Published on”、墙上的账号），正文 14（五个步骤名、六项检查），小标题 20（“AODA · six checks”），导语 18。
- **墙上的文字**（账号和点击提示）落在墙底部的深色渐变带上，不再压在帖子上。
- **导出的 PPT 和 PDF**：墙换成静止的六张（三列两行），尺寸正好填满同一个面板，所以底边仍和左栏齐平；左下角只留一个小的 “@ontariowood” 标签。

## 社媒页：点一张帖子，把它拆开

第 7 页右边的帖子墙，点任意一张，它会从墙上飞出来，拆成三个图层，竖着前后排开，顺序和 Canva 文件里一样：Photo（照片，在最后面）、Protect Ontario（模板叠层：三叶草、Protect Ontario 标和压在文字后面的渐变）、Copy（文案，在最前面）。图层下面是一排图层名，再下面是说明：无障碍检查在这一层看什么。

- **Photo**：Alt text（逐字打出来，像读屏器在念）
- **Protect Ontario**：OPS identity（三叶草和 Protect Ontario 两个 logo，以及渐变是白还是黑）。两个 logo 用的是 Zikang 提供的文件，放在 `src/img/marks/`（`trillium.png`、`protect-ontario.png`），原样放在浅色和黑色的小底板上，没有改动图形本身；要换就放同名文件
- **Copy**：Contrast（文案颜色对它背后画面的对比度：大数字是多数字母背后的值，下面一句给出最弱处的值；一条刻度上标着最低 3 : 1），以及图上的字本身
- **Caption**（不是图层，是随图发的文字）：开头一句、话题标签（每个词的大写字母加粗）、链接

操作：鼠标移到图层、图层上方的编号或下面那排名字上切换；← → 依次走；Esc 或 “← All posts” 回到墙。左栏 AODA 六项里对应的那几项会变橙色。导出的 PPT 和 PDF 里只有静止的墙。

### 图层是怎么来的

三个图层是从 Canva 源文件里分出来的，不是在成图上抠的：

1. 在 Canva 里给用到的页面做一份临时副本（`Socials_Aug2026`、`Socials_July2026`、`Socials_FCLS`、`Socials_NewPartners_Nov2026` 各一份，只含用到的几页）。在副本里依次隐藏文案、隐藏模板叠层，每一步取一张页面渲染图，改动不保存。原设计没有动过。
2. 每张帖子得到三张图：整页（F）、去掉文案（W）、只剩照片（P）。`python3 tools/build-post-layers.py <渲染图文件夹>` 用它们算出图层：
   - 文案 = F 比 W 多出来的部分。文案是单一颜色（取自 Canva 里的文字颜色），所以它的透明度可以精确解出来。
   - Protect Ontario = W 比 P 多出来的部分：一层平滑的白色或黑色渐变，加上不透明的标。用同一个 Canva 模板的帖子共用一张叠层图。
   - 三层叠回去和整页逐像素比较，平均误差在 3 以内（0 到 255）。
3. 输出在 `src/img/layers/`（照片 JPG，文案和叠层是带透明的 WebP，420 × 525），并把文件名、文案位置和对比度写进 `src/partials/posts.json`。

对比度是用文案颜色对“字母背后及紧邻的画面”（已经压过渐变）逐像素算的 WCAG 对比度：`ratio` 是中位数，`low` 是第 2 百分位（最弱处）。

`posts.json` 的其余内容（caption、图片描述、标的位置）由 `python3 tools/build-post-data.py <作品集仓库>` 生成，要先跑它，再跑 `build-post-layers.py`。Alt text 用的是作品集里写的图片描述。

## 第 9 页：一张 KV 的流程

- 左边的流程是 `.vf`（竖线、圆形图标、四站），文字在 `slides.html` 里直接改。
- 右边的画框是 `.kvis[data-keyvis]`，里面叠着四张图：`kv-1.webp`（草图）、`kv-2.webp`（底图）、`kv-3.webp`（粗稿嵌字）、`kv.webp`（成稿，1600×900），都在 `src/img/hg/`。四站加“展开整张”一共四步。图本身大小不变，展开的是画框。
- 前三张是示意图，画成设计工具的画布界面（顶栏、左边图层、右边属性或评论、画布上的画板），不是当时的工作文件，也不是照着任何软件的界面复制的，用的是幻灯片自己的配色。尺寸是 1368×1108（画框 684×554 的两倍），半屏时完整显示。
  - `kv-1`：草图（v2）和两个备选，右边是不同团队的评论（Marketing、Art team、Editorial 和你自己）。草图由 `tools/kv-schematics/sketch.py` 画（铅笔线、马克笔、手写字，字体 Caveat 和 Kalam，OFL 授权，在 `tools/kv-schematics/fonts/`）。
  - `kv-2`：选中的底图，下面是素材库的一排，美术组的评论。
  - `kv-3`：粗稿嵌字，标题图层被选中，标注间距；下面是标题组合的 200% 视图。
  - 重画：先 `python3 tools/kv-schematics/sketch.py <成稿图> /tmp/sk.webp tools/kv-schematics/fonts nopen`，再 `python3 tools/kv-schematics/canvas.py <成稿图> /tmp/sk.webp src/img src/fonts src/img/hg`。评论的文字在 `canvas.py` 里，是示意用的，以 Zikang 确认的为准。
- 导出的 PPT、PDF 里是半屏的裁切图。
- 之前这一页的“一张图的四个阶段”（线框、中保真、高保真、成品轮换，`.sg[data-stages]` 和 `makeStages()`）已经从页面上拿掉，样式和脚本还留在模板里，图在 `src/img/hg/wire.webp`、`mid.webp`；六张成品图现在由第 10 页使用。
- 五行信息表（Product、Audience、Demographics、Technology、Distribution）不在这一页了：同样的内容分散在第 8 页（受众、数字、产出）和第 10 页（发布渠道）。

## 第 10 页：手机里的 Facebook 页面

手机里是 Zikang 做的 Facebook 页面模块（2026-12-10 换上的，原文件是 `arknights-feed-module.html`）。做法和第 4 页的 portal 一样：

- 源文件放在 `src/feed/feed.html`，**不进仓库**（`.gitignore`），build 时加密成 `public/feed.bin`（用同一个解锁值），放映时解密后放进 `<iframe srcdoc>`，宽 390（手机版式），缩放到手机屏幕里。没有源文件时，build 保留已有的 `feed.bin`。
- 和原文件相比改了这几处：宽于 1280 的图缩到 1280 宽的 webp（8.1 MB 变 3.3 MB）；脚本末尾加了一行 `window.__fb={posts,PICS,alts,states}`，让幻灯片读到帖子和图片；页面头像换成 Zikang 给的阿米娅头像（`const avatar`，用在主页头像和每条帖子的头像上，封面上的小字标仍是 `logo`）；帖子时间改成 Facebook 英文界面的写法（July 16, 2025 at 2:00 AM），公开图标的提示改成 Public；样式末尾加了一行隐藏滚动条（手机上没有滚动条，Windows 的滚动条还会让全屏看图窄一截）。换新版本时照这些处理，再跑 `node build.mjs`。
- 右边的英文栏跟着手机走：手机滚到哪条帖子、在手机里点开哪张图，英文栏就显示哪条、哪张。英文写在 `slides.html` 的 `.fb-en` 里，每条帖子一行，顺序和模块里的 `posts` 一致（`data-graphics` 是这条有几张图；`data-img` 是页面还没加载时先用的图）。
- 左边三行（`data-post` 是帖子的序号：0、2、7）是这一页的三步：按 → 或点行，手机滚到那条帖子（帖子顶端停在手机顶栏下面）。
- 页面在幻灯片打开后约 3.5 秒就在后台解密、放进手机，之后一直留着，所以到这一页时已经是活的、停在第一条帖子。
- 页面加载前、以及导出的 PPT 和 PDF 里，手机里是停在第一条帖子的截图（`src/img/hg/fb-post.webp`），英文栏是第一条帖子。截图的 `data-hit` 记着这条帖子的大图在页面里的位置（页面自己的像素，宽 390）。

### 第 9 页到第 10 页的匹配转场

第 9 页最后一步 KV 展开到整页；按 → 时，KV 直接缩小、飞到手机里第一条帖子的大图上（同一张图的贴文版），深色的框同时收窄成手机的机身、再淡出露出真的手机。← 从第 10 页第一步回去时倒着放。实现是 `matchCut()`：两个元素用同样的 `data-match="kv-phone"` 配对，转场画在幻灯片上面一层（`.mt`），两页在下面淡入淡出；落点用手机里那张图的实际位置（页面还没加载时用 `data-hit`）。减少动态效果（reduced motion）时照常用擦除转场。

## FireRanger 海报（暂时不放进演示）

2026-12-09 先拿掉了：封面、路线和结尾页现在只有三个部分。原来的两页（brief 和海报，海报那页按 → 逐个框出四个设计决定）在提交 2f9ae02 的 `src/slides.html` 里，要恢复就从那里取回，再把封面和结尾页的路线加回第 04 站。海报图片（`src/img/poster/`）和样式（`.qa`、`.pz-*`）都还留着。顶部的进度点按各页 `data-stop` 的最大值自动算站数。

海报本身由 `tools/poster/poster.py` 画出来（Inter 字体，背景的树线、火光、余烬、等高线都是代码画的，没有用照片）：

```
python3 tools/poster/poster.py src <输出文件夹>
```

输出 `poster.jpg`（1100 × 1700）、`poster-social.jpg`（1080 × 1350）、`poster-11x17.pdf`（11 × 17 英寸打印版，QR 码是矢量），各附一份 `.html`。幻灯片用的是 `src/img/poster/` 里的 `poster.webp`、`poster-social.webp`，改了海报以后要重新转成 webp 放进去。

海报上的事实都来自 ontario.ca/page/become-fireranger（2026 年 12 月查的）：18 岁以上、可以先申请再上培训、Wildland firefighter 2 起薪 $27.36/小时（4 月到 9 月）、3 月到 5 月入职、北安省 17 个基地、G2 驾照、40 小时 SP100、WFX-FIT。QR 码打开 https://www.ontario.ca/fireranger。2027 季的工资和日期可能变，发出去之前再查一次。

第 13 页四块框的位置写在 `src/slides.html` 里（`.pz-zone` 的 left/top/width/height，单位是海报宽高的百分比），海报版式改了以后要跟着改。

## 社媒页的平台图标

第 7 页左栏底部 “Published on” 后面的四个图标（Instagram、Facebook、X、Pinterest）在 `src/img/platforms/`，是从 Zikang 提供的那张图里裁出来的位图（96 px，四角透明）。要换就放同名文件。

## 软件标签上的图标

Technology 一栏的软件标签（Figma、Blender 等）默认配的是示意性的小图形，不是各家的官方标志。
想换成官方图标：把官方文件放进 `src/img/tools/`，文件名对应标签的 `data-logo`（如 `figma.svg`），再 `node build.mjs`，详见该文件夹里的 README。

## Catalogue 那一页的两个视图

- **Before and after**（默认）：照个人网站上的对比模块做的。旧版和新版叠在一起，中间一条线，拖动它可以多看任意一边；图上和下方说明里的编号一一对应。按 → 依次点亮第 1、第 2 个要点。
- **All 22 pages**：整本 catalogue 的翻页阅读器，点右页翻下一页、点左页翻回去，也可以点分区名或底部的小页直接跳。
- **放大镜**：两个视图按钮右边的圆形按钮（或按 Z）。打开后，鼠标移到 catalogue 上会出现一个跟着鼠标走的镜片，把镜片下的内容放大 2.2 倍，两个视图都能用；再点一次或离开这一页就关掉。
- 导出的 PPT 和 PDF 里固定是 Before and after、线在正中的画面。

## 图片和视频

- 幻灯片里写 `src="@img/文件名.jpg"`，build 时从 `src/img/` 内联进页面并一起加密。
- `public/media/` 放视频（不加密，单独的文件）：第 6 页的 brand film 片段，和封面的循环动画 `cover-loop.mp4`。

## 第三方内容

- 字体：Inter（SIL Open Font License，见 `src/fonts/Inter-LICENSE.txt`）；Raleway Modified、Open Sans（SIL Open Font License，见 `src/fonts/OFL.txt`，海报页用），来自 `@ongov/ontario-design-system-global-styles`
- PptxGenJS 4.0.1（MIT，见 `public/vendor/pptxgenjs-LICENSE.txt`）
