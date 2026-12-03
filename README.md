# Android 存档管家

Windows 桌面工具：数据线连接手机 → 自动列出应用 → 差分定位单机游戏存档 → 备份到电脑 → 恢复到任意手机，实现跨机同步游戏进度。

纯 adb 实现，不刷机、不改系统分区、不影响保修。

| 设备 | 游戏 |
|---|---|
| ![设备](docs/screenshots/device.png) | ![游戏](docs/screenshots/games.png) |

| 存档识别 | 备份库 |
|---|---|
| ![存档识别](docs/screenshots/save.png) | ![备份库](docs/screenshots/backup.png) |

> 截图由 `preview.py` 生成，序列号与本地路径会自动打码，游戏列表只展示疑似游戏。

---

## 运行

```bat
run.bat
```

或直接用 Python 启动：

```bat
pip install -r requirements.txt
python main.py
```

依赖只有 PySide6。`run.bat` 会优先使用本机的 conda 解释器，找不到则回退到 PATH 里的 `python`。

**获取 adb**：仓库不内置二进制，首次使用先跑一次（约 8 MB，只写入项目目录）：

```powershell
powershell -ExecutionPolicy Bypass -File setup_adb.ps1
```

装完会落在 `tools/adb/platform-tools/adb.exe`。也可以自行安装 Android Studio，程序会依次从配置、项目内置、PATH、`ANDROID_HOME` 里找 adb。

离线自检（不连手机）：

```bat
python selftest.py
```

### 打包成 exe

```powershell
powershell -ExecutionPolicy Bypass -File build_exe.ps1
```

输出 `dist\release\Android-Gamesaves-vX.Y.Z-win64.zip`（约 52 MB），内含 exe、内置 adb 和说明，解压双击即用，不需要装 Python。

> 注意：conda 版 Python 打包时需额外补 `Library\bin\sqlite3.dll`，否则 exe 启动会因 `ImportError: _sqlite3` 直接退出。`build_exe.ps1` 已自动处理。

---

## 使用流程

1. **设备页**：手机开启「开发者选项 → USB 调试」，插线，在手机弹窗点「允许」。
2. **游戏页**：点「扫描手机应用」。工具会按外部数据目录、引擎 so（Unity/Cocos/Unreal/Godot）、包名特征、最近活跃时间打分排序。也可以「手动指定包名」。
3. **存档识别页**：
   - ① 记录基线快照
   - ② 拿起手机，进游戏存一次档，退出游戏
   - ③ 比对并定位 —— 两次快照之间变化的文件就是存档
   - 确认路径后点「保存路径并立即备份」
4. **备份库页**：换一台手机连上，选中备份 →「恢复到当前设备」。

恢复前会自动对目标机现有存档做一次快照，出问题可回滚。

---

## 核心原理

**为什么用差分而不是猜路径**

游戏存档位置五花八门，靠扩展名白名单猜准确率很低。这里改为前后对比：

- 先拉取 `/sdcard/Android/data/<包名>/` 全量快照（小目录逐文件 SHA-1，大目录读 mtime+size）
- 用户存档后再拍一张
- 差异文件 → 反推公共父目录 → 得到存档目录

启发式打分只作为候选提示，差分结果才是主依据。

**备份包结构**

```
<包名>_<时间>_<随机>.zip
├── manifest.json        包名、版本、机型、文件清单
└── payload/0000/...     第 1 个存档路径的内容
    payload/0001/...     第 2 个存档路径的内容
```

恢复时把每个 payload 打成 tar.gz 推到 `/sdcard/.android_gamesaves/` 再解开，一次覆盖整棵目录，比逐文件 push 稳定。

---

## 能力边界

| 场景 | 支持情况 |
|---|---|
| 存档在 `/sdcard/Android/data/<包名>/` | ✅ 免 root 完整支持 |
| 存档在 `/data/data/<包名>/`（Unity PlayerPrefs、SQLite） | ❌ 需 root，当前版本只探测不写入 |
| 单机游戏进度同步 | ✅ |
| 联网游戏 / 账号绑定进度 | ❌ 存档绑账号或设备，不在设计范围内 |

> **为什么不用 `adb backup` 兜底**
>
> Android 12（API 31）起，系统对 `targetSdk ≥ 31` 的应用关闭了 `adb backup` 的数据导出，只有清单里 `android:debuggable="true"` 的应用例外。实测（OPPO K10 5G / Android 14）：即使应用带 `ALLOW_BACKUP` 标志，备份产物也只有 47 字节文件头、0 个条目；拿一个确定有 31 MB 数据的工具类应用做对照，结果完全一致。
>
> 所以内部存储的存档在本工具里只能"探测到、拿不到"，属于系统设计限制，不是 ROM 差异，也不是配置问题。

**"外部目录有没有存档"会被单独判断。** 很多 Unity 游戏虽然建了
`Android/data/<包名>`，但里面只有 `il2cpp` 元数据和 Analytics 日志，存档其实在内部存储。
扫描结果的「外部数据 / 存档」列会直接标注：

- `有存档特征` —— 看到 save/slot/profile 之类的目录或存档后缀文件，可以提取
- `仅运行数据` —— 目录里只有引擎产物，免 root 拿不到存档
- `外部目录为空` —— 建了目录但一个文件都没有

这样不用等备份跑完才发现是空的。

跨机恢复的三个常见失败点，工具会在恢复前提示：

- 存档绑定了 `android_id` 或账号，换机解不开
- 游戏大版本不匹配，存档格式已变
- 不同渠道服（官服 / 应用商店服）包名或签名不同

---

## 目录结构

```
Android_Gamesaves/
├── main.py                 入口
├── run.bat                 启动脚本
├── selftest.py             离线自检
├── preview.py              界面截图（开发用）
├── app/
│   ├── config.py           路径与配置（所有数据只落在项目目录）
│   ├── adb/
│   │   ├── client.py       adb 命令封装
│   │   └── device.py       设备属性、应用枚举、目录探测
│   ├── core/
│   │   ├── models.py       数据结构
│   │   ├── gamescan.py     游戏打分识别
│   │   ├── snapshot.py     快照 / 差分 / 目录推断
│   │   ├── detect.py       启发式存档识别
│   │   ├── backup.py       备份与恢复引擎
│   │   ├── storage.py      SQLite 索引
│   │   └── tasks.py        线程池
│   └── ui/                 界面（设备 / 游戏 / 存档识别 / 备份库）
├── tools/adb/              内置 platform-tools
└── data/                   运行时生成
    ├── gamesaves.db        备份索引
    ├── backups/            备份 zip
    └── tmp/                临时快照
```

**所有数据都在项目目录内**，不写 C 盘、不改注册表、不留系统级残留。

---

## 后续可做

- root 增强模式：读写 `/data/data/<包名>/`，覆盖 Unity PlayerPrefs 那批存档（需要先解决 uid / SELinux context 还原）
- 应用图标与真实名称：解析 APK 的 resources.arsc
- 备份去重与增量：同一存档多次备份只存差异
- 校验恢复结果：恢复后再拍一次快照与备份清单比对
- 定时自动备份：手机插上就自动快照一次
