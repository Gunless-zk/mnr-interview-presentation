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
- 小标题统一写成 “Part N · 作品 · 这一页的位置”，例如 “Part 1 · Ontario Wood · 2 of 5, inside the portal”。
- 幻灯片上的字不用灰色：全部是黑色（深色底上是白色），只有红橙色的强调和 “To confirm” 标签例外。做法是在 `.slide` 上把 `--ink-2`、`--mut` 指到 `--ink`，把 `--on-dark`、`--dark-2` 指到白色；幻灯片外面的界面（解锁页、底栏、总览）不受影响。新写样式时文字颜色继续用这几个变量，不要写死灰色。

- 全部用 Inter 字体，灰阶配色：近黑、白和几档灰，外加一个火警方向的红橙色点缀，只用在小标记上（每页的小圆点、路线上海报那一站、翻页的细边、进度条）。细线、圆点、小标签，标题前半黑、后半灰，留白多。
- 四个部分串成一条线：封面底部是一条“路线”，每页右上角是它的缩小版，01 到 04 依次排开，最后一站（新做的海报）用红橙色圆点。
- 招聘海报那一页单独按 Ontario 的视觉规范做。
- 动效：解锁时黑色圆形铺满再打开；翻页是一道细边扫过，下一页紧跟着展开；标题逐词升起；封面作品卡片飞入后缓慢漂浮；路线从左到右画出，圆点依次出现。
- 所有入场动效只在当前页播放，静止状态就是完成状态，所以导出的 PPT、PDF 和缩略图都是完整画面。系统开了“减少动态效果”时动效自动关闭。

## 目前的页面（12 页）

讲稿和每页的时间在排练计时器里（全部 12 页，计划 6:19，上限 10:00）。

Ontario Wood 这部分的讲法：我设计并开发了 partner portal；portal 里面有 catalogue 和 brand film；portal 之外还有社媒；另外还有一个内部工具：AODA 文档自检。第 3 页的 Selected work 里，catalogue 和社媒合成一格 “Graphic design”（点进去到 catalogue 那页）

| # | 页面 | 会动的地方 |
| --- | --- | --- |
| 1 | Cover | 文字后面是一段 Blender 做的循环动画（解锁页也是它）：等高线画出的一片山，中央山顶一个火橙色标记，线条从山顶往下流，镜头绕着山转。进入时画面从山顶的标记向外打开。原来的作品卡片拿掉了 |
| 2 | About me | 标题第一行在 Hi, / Bonjour, / 你好， 之间切换；底部是一条经历线 |
| 3 | Ontario Wood, and how I work（Part 1 的 intro） | 标题旁边是一句话介绍和职位；左边五行（Take initiative、Research、Propose、Present、Build：序号、名称、一行说明），高度和右边两行两列的作品小图对齐；小图上有名称标签，点任意一张跳到那一页。这一页没有分步 |
| 4 | The partner portal | 右边的浏览器窗口里是真的在运行的 portal：选语言、滚动、翻 catalogue、搜地图都可以。窗口栏右侧两个按钮：重新开始、放大 / 缩小（也可以按 B） |
| 5 | Point-of-sale catalogue（portal 里面，1/2） | 新旧对比（可拖动），另有整本翻页视图；放大镜（Z） |
| 6 | Brand guidelines film（portal 里面，2/2） | 默认暂停在一张剧照上，点画面（或按 P）播放 14 秒带声音的片段；按 → 或点影片下方那一栏，展开 DaVinci Resolve 的剪辑时间线（13 条视频轨、88 个片段、23 个标记），鼠标指到片段上显示名称 |
| 7 | Social posts in plain language（portal 之外） | 左边：发帖流程（Draft → Review → Accessibility check → Approval → Publish），无障碍检查那一站下面展开 AODA 的六项；右边：帖子墙四列反向滚动，点任意一张会把它拆成三个图层（见下）。这一页没有分步 |
| 8 | An AODA self-check（内部工具） | 右边窗口里是真的在运行的自检工具（src/aoda/aoda.html，加密为 aoda.bin，离线、不上传文件）：可以点 “Try a sample Word document” 看报告。窗口栏右侧：重新开始、放大 / 缩小（B） |
| 9 | Arknights, in Traditional Chinese（Part 2 的 intro） | 版式和第 3 页相同：左边五行（Listen、Measure、Coordinate、Produce，来自简历，加一行指向下一页），右边四张素材图。一步：点击（或按 →），深色的作品墙从四张图的位置铺开到整页，四张图飞到下面一排，上面再进来三张（`src/img/hg/gl-*.webp`）；点任何一张放大，再点一下缩回；← 收起。导出的 PPT 和 PDF 只有作品墙打开之前的样子 |
| 10 | One key visual, from sketch to final | 左边：竖着的流程四站（Sketch → Base art → Rough layout → Final），当前一站在白卡片上。右边：画框里依次是三张设计工具画布的示意图（草图和各团队评论、选底图、嵌字和间距），第四步擦到成稿 KV；第五次按 →（或点图）画框展开成整张 KV |
| 11 | Arknights posts, in the feed | 左边：三类图文贴（Gameplay explainer、Event announcement、Character showcase）。中间：手机里是 Facebook 页面模块，能滚动、点图放大。右边：手机里当前这条帖子的英文和它的几张图。按 → 走三类（两步），手机滚到那条帖子 |
| 12 | FireRanger poster, three seconds at a career board（Part 3，只有这一页；Frontier Messenger 那页 2026-12-11 删掉了） | 左边：五行信息表（Product、Audience、Demographics、Technology、Distribution，Distribution 里有三个尺寸的小图），下面是两项规范（Ontario Visual Identity 的五个颜色；最弱几处文字对比度和 AA 线的条形图）。中间：Letter 海报。右边：一条分段的竖线和四条标注，每条对着海报的一层（什么时候读到、读者问什么、海报怎么答）。进入时一条光线从上到下扫过海报，竖线和标注跟着出现；按 → 走四步，每步点亮一层，其余变暗 |
| 13 | Thank you | 深色底、等高线背景和路线，三站都走过了；catalogue 封面和 KV 两张卡片飞入 |

导出的 PPT 和 PDF 里，这些都是静止的完成画面（标题固定为 Hi,，portal 是首屏的截图，帖子墙是 6 张的网格，影片是剧照加展开的剪辑时间线，第 9 页是半屏的 KV，第 10 页是 feed 的最上面两条）。

## 解锁页和封面的动画：办公楼从地图里长出来（Blender）

解锁页和封面后面是同一段用 Blender 渲的动画（2026-12-11 定稿）。片头是由光点组成的黑白 AFFES 徽章：它先正对镜头，然后躺倒平铺到地图上，蓄力后爆开（闪光、贴地扫开的一圈火色冲击波），光点带着拖尾飞散，落成由点组成的等高线底图；接着镜头跟着一个光点依次飞到五个办公地点，每个地点生成出来、停两秒。顺序：**01 Sault Ste. Marie（70 Foster Dr，Roberta Bondar Place）→ 02 Toronto（438 University Ave）→ 03 Peterborough（300 Water St，Robinson Place）→ 04 Dryden（479 Government St）→ 05 Garson（6150 Skyline Dr，Sudbury 机场的 Fire Management Headquarters，停机坪上三架 CL-415，另有一架在滑行道上滑行）**。片尾把片头倒过来（等高线的点收拢成徽章，立起来），和片头接成循环。颜色跟着演示稿：黑底、灰度、一个火橙色。徽章图是 Zikang 提供的文件（`affes-emblem.png`，不进仓库）。

**数据来源**（都要署名；署名在封面底部一行小字）：

- 建筑轮廓、楼层数、道路、人行道、停车场、停机坪、树、水面：OpenStreetMap（© OpenStreetMap contributors，ODbL），通过 Overpass API 下载办公楼周围 900 米。
- 地形高度：Terrain Tiles（Mapzen，放在 AWS 的开放数据里；加拿大部分按 Open Government Licence – Canada 授权）。
- 字体：Inter（SIL OFL），坐标字是 Inter SemiBold 的实体字。
- 没有高度数据的楼层数是估的；飞机的位置是摆的。办公楼自己的分块（`parts.py` 写出每个地点的 `parts.json`）是对照街景照片定的：Sault Ste. Marie 分成东北玻璃高楼（7 层，东南端一块更高的实墙）、花坛正对的 5 层柱框楼、入口连廊和门廊雨棚、楼梯塔、带柱廊的弧形翼楼；Garson 北半边 1 层坡屋顶、南半边 2 层平顶；Dryden 西翼 1 层。Sault 旁边那栋是停车楼（开放式车库，层数按 4 层估）。

**场景**（`tools/office-scene/make_office.py`，Blender 自带的 numpy，不依赖插件）：

- 每个地点一个 1:100 模型：办公楼白模（窗格、栏杆、屋顶设备、旗杆、灌木），周围建筑深灰（窗格、屋顶机组、女儿墙，独栋房子是坡屋顶带烟囱），树分阔叶、针叶、柱形三种，车有轿车、SUV、皮卡、面包车、货车、公交六种。
- 街道（`streets.py`，在云端用 shapely 算好，写成每个地点文件夹里的 `streets.json`）：路口合并的整片路面、抬高的人行道和路缘、环形路中间的绿岛、中线和车道线、路口斑马线、平滑边缘的停车场 / 停机坪 / 水面、车道（车流沿着走）、补种的行道树和林子。没有这个文件时退回旧的画法。
- 动效全部由共享的“时钟”节点组驱动（`Office clock`：时钟、calm、leave，以及不停走的影片秒数）：底图是由点组成的等高线（圆盘里外一致），一直往坡上流动；地点开始时一圈光波从办公楼扫过地图；办公楼从里往外一层层出现（体块 → 楼层板 → 真实外墙 → 立面细节 → 屋顶和雨棚），每层出现时闪一下火色；闪橙、闪白、真实光影淡入；车开始行驶（每辆车每帧一个关键帧，沿车道，在圆盘边缘缩没）；地块红线呼吸，并有一个亮点绕着跑；标记（圆环加号）出现，上方的坐标（经纬度一行、海拔一行，居中，大小等于页面上的地名）带着白热的前沿逐字打出；离开时标记收成光点。
- 线上用的镜头是 `far`：2640×960，60 帧/秒，景深比静帧浅（`SHARP`），没有运动模糊。

**时间线**（每个地点 465 帧，60 帧/秒）：1–60 飞入，61–405 地点本身（生成 4.5 秒 + 停 1.25 秒，最后半秒标记收成光点），406–465 飞出。

**飞行**：每段飞行里镜头转约 32°，地点的模型碎成小方粒散掉（飞入时聚拢），只剩等高线底图；交接那一帧每个地点的画面完全相同（同一套点阵、同一组等高线），所以转场不跳。

**拼接**（`join.py`，numpy + OpenCV；`JOIN_LOGO=affes-emblem.png` 加上徽章片头和片尾）：片头 258 帧（徽章停 66 帧、躺倒 51 帧、爆开成底图 60 帧、镜头从静止加速飞到第一站 81 帧），然后每个地点自己的 345 帧，接上“飞出 + 下一个的飞入”（中间 13 帧交叉淡化），每个地点占 452 帧 = 7.53 秒；最后一站之后是片尾 194 帧。整段 2605 帧、43.4 秒。光点在这里画：从标记升起，直线前进并随镜头略向右弯，落地前一圈瞄准环收拢到地块上，落地时闪一下、溅出火花、升起一道光柱（楼在光柱里长出来）。徽章和底图之间的换算用每个地点的 `handoff.json`（飞行平面到画面的逐帧投影）。可以分几个进程并行（`JOIN_PART=i/k`），中途停下再跑会接着做。

**怎么做**（在 Zikang 的电脑上：`Documents\mnr-cover-loop\offices\`）：

```
python3 tools/office-scene/streets.py <offices 文件夹>                # 每个地点写出 streets.json（需要 shapely）
render60.bat                                                           # 五个地点依次渲染（blender -b ... --view far --anim --fps 60 --size 2640x960 --spp 64 --gpu），已有的帧会跳过
python3 tools/office-scene/parts.py <offices 文件夹>                  # 办公楼的分块 parts.json（需要 shapely）
JOIN_LOGO=affes-emblem.png python3 join.py film60c_join3 saultstemarie/film60c toronto/film60c peterborough/film60c dryden/film60c sudbury/film60c
blender -b --factory-startup --python encode_blender.py -- film60c_join3 all prores,master      # 母版
H264_CRF=30 / HEVC_CRF=31 / AV1_CRF=42  blender -b ... encode_blender.py -- film60c_join3 all h264crf | hevccrf | av1crf   # 网页版，都用恒定质量
ffmpeg -i web/cover-loop-hevc-crf31.mp4 -c copy -tag:v hvc1 -movflags +faststart cover-loop-hevc.mp4   # Safari 要 hvc1
```

- RTX 3080 上每帧 3–6 秒（降噪在显卡上），五个地点约 3 小时。母版在 `film60/master/`：ProRes 422 HQ（约 2.7 GB）和 crf 10 的 H.264。
- 网页版每个文件都要小于 25 MiB（Cloudflare 静态文件的上限）：AV1 23.5 MiB（crf 42）、HEVC 22.5 MiB（crf 31）、H.264 24.1 MiB（crf 30）。三个都用恒定质量：码率模式在粒子爆开和飞行段会糊成色块。飞行段（模型碎成颗粒）和徽章爆开最费码率，所以 crf 比上一版高。
- 加一个地点：在 `SITES` 里加一项（经纬度、目标建筑的 OSM 编号、`far` 镜头、`tag` 坐标文字），跑一次 `streets.py`，再加进 `render60.bat` 和拼接的参数。

**幻灯片这边**：

- 视频有三个来源，浏览器挑第一个能放的：AV1（Chrome、Edge、Firefox；同样大小下最清楚）、HEVC（Safari）、H.264（其余）。
- 解锁页分两步（`#gate[data-step]`）。第一步：左边大标题和 Presenter，右边动画，底部正中 Next；右下角是当前地点的卡片（编号、地名、刻度尺），右边缘是整屏高的描边地名。卡片和描边字按视频时间切换（`PLACE`：片头 258/60 秒之后，每段 452/60 秒，从 1.95 秒显示到 5.25 秒；片头片尾不显示卡片）；地名出现时像解码一样跳字，描边字一笔笔画出来。第二步：日历卡片滑入。
- 封面：`.cv-loop` 显示视频中间偏左的一段（`object-position: 24.5%`），卡片也在右下角。系统开了“减少动态效果”时两处都显示建成后的静帧（`media/cover-still.jpg` 和 `src/img/cover-loop.webp`）；导出的 PPT 和 PDF 里也是这张。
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

## FireRanger 海报（第 12 页）

2026-12-11 替换 Frontier Messenger 那一页，封面和结尾页路线的第 03 站改成 FireRanger poster。

海报来自 Figma 文件 “Ontario FireRanger recruitment poster”（hz9qeJkpCzIsCB78fEm0SH）：幻灯片用 frame “v1 Letter (8.5 x 11 in) - CL-415 aerial hero”（44:118，按 3 倍导出），右边是 “Instagram 4:5 (1080 x 1350) - CL-415 hero”（39:2）。存成 `src/img/poster/fr-letter.webp`（1224 × 1584）和 `fr-social.webp`（810 × 1013）。Figma 里改了海报以后，要重新导出、换这两个文件。海报上的截止日期还是 [CLOSING DATE] 占位符。

版式是“标注展品”（样式 `.fr-*`，在 `src/template.html`）。海报的四层和位置都写在 `src/slides.html` 这一页里，单位是海报高度的比例：Hook 0–35.4%，数字 35.4–46.84%，两栏清单 46.84–76.26%，申请栏 76.26–91.92%。同一组数字用在三处：`.fr-zone` 的 top / height，竖线 `.fr-rail i` 的 `--s`（起点）和 `--h`（高度），标注 `.fr-notes li` 的 `--c`（这一层的中点）。海报版式改了，这三处要一起改。

动效：`.fr` 上的 `--t0`（光线出发的时间，1.5 秒）和 `--T`（扫完整张海报的时间，2.2 秒）。竖线每一段按自己的位置和高度跟着光线长出来，标注在光线经过这一层中点时出现。导出和打印时没有光线，其余都是完成后的样子。

图片：`fr-letter.webp`（Figma v1 Letter，1224 × 1584）是主图；Distribution 行的三张小图是 `fr-letter-s.webp`、`fr-tabloid.webp`（11 × 17 v1，节点 7:2）、`fr-social.webp`（Instagram 4:5，节点 39:2）。

左下的对比度条形图用的是海报设计说明里的数字（在渲染图上量的最差值）：照片上的主标题 6.7 : 1，深橙底上的白字 5.2 : 1，照片上的黄色大号数字 4.6 : 1（大字标准是 3 : 1）。条从 1 : 1 画起，到 8 : 1 为满，红线是 AA 的 4.5 : 1。旁边是 Ontario Visual Identity System 2.0 的五个颜色（#F15A22、#CC3300、#FEE1D9、#FCAF17、#1A1A1A）。四条标注的理由（暑期工而不是使命感、数字都来自 ontario.ca、六条要求可以逐条对照、网址加二维码、可以先申请后补训练）都出自那份设计说明；受众是 18–25 岁、大学和学院的 career board。讲稿最后一句说发布前还缺截止日期、法文版和带标签的 PDF，也来自说明的待确认事项。

更早那张黑底树线海报（`tools/poster/poster.py` 画的，`src/img/poster/poster.webp`）不再用；它的两页在提交 2f9ae02 的 `src/slides.html` 里。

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
- `public/media/` 放视频（不加密，单独的文件）：第 6 页的 brand film 片段，和解锁页、封面的动画 `cover-loop.mp4`。

## 第三方内容

- 字体：Inter（SIL Open Font License，见 `src/fonts/Inter-LICENSE.txt`）；Raleway Modified、Open Sans（SIL Open Font License，见 `src/fonts/OFL.txt`，海报页用），来自 `@ongov/ontario-design-system-global-styles`
- PptxGenJS 4.0.1（MIT，见 `public/vendor/pptxgenjs-LICENSE.txt`）
