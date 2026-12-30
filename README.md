# SWF (AS2/AVM1) 转安卓离线 APK：方法与工具

![SWF 转安卓离线 APK 方法与工具海报](docs/poster.png)

把老 Flash 游戏（ActionScript 2 / AVM1）做成安卓离线可玩 APK 的一套流程和踩坑记录。运行时用 Ruffle Web（WASM）解释 SWF，外面套一层触屏控制 `pad.js`，再放进 Capacitor WebView 打成 APK；游戏逻辑改动直接在 SWF 字节码上打补丁，不需要原工程源码。

**前提**：只处理你自己拥有合法授权的游戏文件。本仓库不包含任何游戏本体、SWF、APK、素材、字体、存档、Ruffle 运行时二进制或签名密钥；`tools/` 中的补丁脚本是实际项目的做法留档，里面的文件偏移和数值属于示例，不是通用配置。

## 总体流程

1. **解包与定位**：CWS/FWS 解出 SWF tag 流，按 `DoAction`(12) / `DoInitAction`(59) / `DefineSprite`(39) 找到目标脚本；常量池与 `ExportAssets`(56) 用来定位元件和方法名。
2. **反汇编与补丁**：`work/dis_avm1.py`、`work/avm_asm.py`、`work/inspect_avm.py` 做反汇编、汇编与精确指令边界扫描；`work/patch_v*.py` 是逐版补丁留档。等长替换优先，需要插入时用段替换 + 重映射全部跳转偏移，最后同步 `codeSize`、tag 长度和 SWF `FileLength`，重压为 CWS。
3. **静态校验**：`work/stack_check_clean.py` 做栈深度数据流检查，配合分支落点检查，能在跑游戏之前抓出漏包 push、跳转越界、函数声明长度错误。
4. **Web 层**：`web/index.html` 用 Ruffle Web 加载 SWF，`web/pad.js` 提供虚拟摇杆、自定义按键、焦点补偿、防卡键、查看模式（合成 pointermove 触发物品说明，抬手移出画布收起）。`web/trainer.js` 是读写/导出本地存档的模板。
5. **安卓壳**：`android/` 是 Capacitor 工程。`MainActivity.java` 做沉浸式全屏，`AndroidManifest.xml` 锁 `sensorLandscape`。把 `web/` 下的 HTML/JS 与 Ruffle 运行时、游戏 SWF 放进 `android/app/src/main/assets/public/` 后离线打包。
6. **验证**：`work/e2e_server.js` + `work/test_v*.js` 用无窗口 Chrome CDP（视口 1000×560、禁用缓存）驱动点击与截图，控制台 0 报错后再打 APK；APK 打完从包内抽 SWF 校验 MD5，别信 `UP-TO-DATE`。

## 目录

| 路径 | 内容 |
|---|---|
| `web/` | 触屏层 `pad.js`、页面模板 `index.html`、存档工具 `trainer.js` |
| `android/` | Capacitor 安卓工程源码（沉浸式全屏、横屏锁定、离线打包配置） |
| `work/` | AVM1 反汇编/汇编/检查工具、逐版补丁脚本、CDP 无窗口验证脚本 |
| `docs/` | 功能地图与问题清单（含版本演进、问题台账、AVM1 避坑清单） |
| `奥库兹2手机移植-项目经验与方案.md` | 实际项目的完整经验与方案总结 |
| `项目档案.md` | 项目决策、版本记录、关键坑 |
| `*.py` / `*.js` | 早期解包、字体子集、字符串抽取、CDP 驱动脚本 |

## AVM1 / Ruffle 关键坑

- **Ruffle 的 `DefineFunction2`**：具名函数（name 非空）走 `define_local` 不压栈，只有匿名（`name=""`）才会把函数对象留在栈上；声明长度必须等于 `len(meta)+2`，少 2 字节整个函数失效。
- **脚本末尾追加不可达**：追加在脚本末尾的代码常常落在可达 `end` 之后不执行，要插进会跑的函数体末尾并同步 `codeSize`。
- **中间扩容会白屏**：在主脚本中间插入字节会让后续所有跳转错位；改用等长替换，或在允许的函数体/精灵首帧内插入并重映射跳转。
- **跳转指令是 5 字节**：`[opcode][u16 length=2][s16 offset]`，偏移相对指令结束位置。
- **`CallFunction` 只接函数名字符串**：要调用 `_root.__foo` 这类函数属性必须用 `CallMethod`；否则函数根本不执行。
- **`push` 载荷必须包一层**：字符串/整数/布尔 token 只是 payload，要经 `push(...)` 包成 `0x96` 指令；裸 token 的第一个 `\x00` 会被当成 `end`。
- **函数体内 `0x00` 填充**：反汇编器可能提前停，用按 opcode 长度规则（`>=0x80` 带 u16 长度）的扫描器拿指令边界，别手数十六进制。
- **一次性定位**：给打开时才实例化的面板对齐位置，在精灵首帧挂一次 `onEnterFrame`，对齐后 `onEnterFrame=undefined` 自删，不占每帧性能；`getBounds(_root)` 含不可见命中区时需要实测补偿量。

## 触屏与安卓坑

- 触摸没有 hover：查看模式用合成 `pointermove`/`pointerleave`（`pointerType: 'mouse'`）驱动原版 `onRollOver`/`onRollOut`，抬手把鼠标移出画布收起说明。
- 合成点击前后要补焦点，否则 Ruffle 偶尔丢触控；失焦、切后台时释放所有按键防卡键。
- 竖屏不能玩就在 Manifest 锁 `sensorLandscape`，沉浸式全屏在 `onCreate`/`onResume`/`onWindowFocusChanged` 都调一次 `hideSystemBars`。
- 每次改完 JS/HTML 必须改引用版本号（如 `pad.js?v=17`），否则安卓 WebView 或浏览器吃缓存。

## 自己跑起来

```bash
# 1. 准备 web/assets/public：pad.js、index.html、trainer.js、ruffle.js、*.wasm、字体、你有权使用的 SWF
# 2. 启动本地静态服务，用无窗口 Chrome CDP 验证
node work/e2e_server.js
node work/test_v30_map.js

# 3. 离线打 APK
cd android
export JAVA_HOME="<你的 JDK 17 路径>"
./gradlew assembleDebug --offline
```

## 许可

原创脚本与文档按 MIT 许可提供；第三方运行时（Ruffle）、字体及游戏本体版权归各自权利人所有，本仓库不含这些文件。
