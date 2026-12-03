"""游戏识别。

Android 没有可靠的"这是不是游戏"的系统标记（国产游戏普遍不填 category），
所以这里用多信号打分：外部数据目录、游戏引擎 so、包名特征、体积、活跃时间。

重要：很多普通 App（QQ、慕课、银行）也内嵌 Unity/Cocos 做广告或小游戏，
所以引擎特征必须和"非游戏应用"负向特征一起用，否则误判会非常严重。
最终结果只作为排序和建议，用户始终可以手动勾选任意应用。
"""

from __future__ import annotations

import time

from ..adb import Device
from .models import GameCandidate

ENGINE_SIGNATURES: dict[str, tuple[str, ...]] = {
    "Unity": ("libunity.so", "libil2cpp.so"),
    "Cocos": ("libcocos2djs.so", "libcocos2d.so", "libcocos.so", "libcocos2dx.so"),
    "Unreal": ("libUE4.so", "libUE5.so", "libUnreal.so"),
    "Godot": ("libgodot_android.so",),
    "GameMaker": ("libyoyo.so",),
    "RPG Maker": ("libnw.so",),
    "CryEngine": ("libcryengine.so",),
}

GAME_KEYWORDS = (
    "game",
    "games",
    "tmgp",
    "sgame",
    "battle",
    "puzzle",
    "arcade",
    "casual",
    "rpg",
    "mihoyo",
    "hypergryph",
    "lilith",
    "papergames",
    "taptap.game",
)

# 显然不是单机游戏的应用特征（包名小写后做包含匹配）
NON_GAME_HINTS = (
    "mobileqq",
    "wechat",
    "tencent.mm",
    "alipay",
    "unionpay",
    "baidumap",
    "amap",
    "gaode",
    "map",
    "maps",
    "bank",
    "credit",
    "insurance",
    "securities",
    "taobao",
    "tmall",
    "jingdong",
    "pinduoduo",
    "suning",
    "vipshop",
    "youku",
    "iqiyi",
    "qiyi",
    "bilibili",
    "kuaishou",
    "douyin",
    "weibo",
    "wps",
    "office",
    "mail",
    "browser",
    "ucmobile",
    "quark",
    "launcher",
    "inputmethod",
    "camera",
    "gallery",
    "music",
    "cloud",
    "gamecenter",
    "gamestore",
    "appstore",
    "market",
    "edu",
    "mooc",
    "news",
    "reader",
    "dictionary",
    "translate",
    "weather",
    "oplus.games",
    "oplay",
    "xgame",
    "epicgames.portal",
    "taptap",
)


def pretty_name(package: str) -> str:
    tail = package.rsplit(".", 1)[-1]
    if len(tail) < 3 or tail.isdigit():
        return package
    return tail


# 外部目录里这些名字是引擎 / 缓存 / 日志产物，不代表存档
NOISE_DIRS = {
    "il2cpp",
    "unity",
    "cache",
    "code_cache",
    "lib",
    "libs",
    "logs",
    "log",
    "analytics",
    "tmp",
    "temp",
    "crash",
    "tombstones",
    "oat",
    "no_backup",
    "files",
    "mounted",
    "obb",
}

SAVE_HINTS = (
    "save",
    "slot",
    "profile",
    "userdata",
    "player",
    "record",
    "progress",
    "存档",
    "backup",
)

SAVE_SUFFIX = (
    ".sav",
    ".save",
    ".db",
    ".sqlite",
    ".sqlite3",
    ".xml",
    ".json",
    ".plist",
    ".slot",
    ".profile",
    ".dat",
    ".bin",
)


def classify_layout(top: list[str], files_children: list[str]) -> str:
    """根据外部目录结构判断里面到底是不是存档。

    很多 Unity 游戏会在 Android/data 下建目录，但里面只有
    il2cpp 元数据和 Analytics 日志，存档其实在内部存储。
    """
    if not top and not files_children:
        return "外部目录为空"

    names = [n.lower() for n in top if n.lower() != "files"]
    names += [n.lower() for n in files_children]
    if not names:
        return "仅运行数据"

    for name in names:
        if any(hint in name for hint in SAVE_HINTS) or name.endswith(SAVE_SUFFIX):
            return "有存档特征"
    if all(name in NOISE_DIRS for name in names):
        return "仅运行数据"
    return "结构未知"


def _detect_engines(libs: list[str]) -> list[str]:
    lowered = [x.lower() for x in libs]
    found: list[str] = []
    for engine, signatures in ENGINE_SIGNATURES.items():
        if any(sig.lower() in lowered for sig in signatures):
            found.append(engine)
    return found


def scan(
    device: Device, on_progress=None, only_game_like: bool = False
) -> list[GameCandidate]:
    def report(pct: int, text: str) -> None:
        if on_progress:
            on_progress(pct, text)

    report(3, "读取应用列表…")
    apps = device.list_third_party()
    if not apps:
        return []

    packages = [a["package"] for a in apps]
    report(20, f"发现 {len(packages)} 个第三方应用，检查外部数据目录…")
    external = device.external_info(packages)
    report(55, "探测游戏引擎特征…")

    install_dirs = {a["package"]: a["install_dir"] for a in apps if a["install_dir"]}
    libs = device.libs_of(install_dirs)
    report(85, "排序与打分…")

    now = int(time.time())
    candidates: list[GameCandidate] = []
    for app in apps:
        pkg = app["package"]
        lower = pkg.lower()
        ext = external.get(pkg, {})
        engines = _detect_engines(libs.get(pkg, []))
        has_ext = bool(ext.get("has_external"))
        non_game = any(hint in lower for hint in NON_GAME_HINTS)

        score = 0
        reasons: list[str] = []

        if has_ext:
            score += 20
            reasons.append("有外部数据目录")

        if engines:
            score += 25
            reasons.append("引擎：" + "/".join(engines))
            if has_ext:
                score += 15
                reasons.append("引擎与外部目录同时存在")

        if any(k in lower for k in GAME_KEYWORDS):
            score += 20
            reasons.append("包名含游戏关键字")

        if non_game:
            score -= 35
            reasons.append("疑似非游戏应用")

        size_kb = ext.get("size_kb", 0)
        if size_kb > 20 * 1024:
            score += 5

        mt = ext.get("mtime", 0)
        if mt and now - mt <= 7 * 86400:
            score += 10
            reasons.append("最近 7 天有活动")

        candidates.append(
            GameCandidate(
                package=pkg,
                apk_path=app["apk_path"],
                install_dir=app["install_dir"],
                display_name=pretty_name(pkg),
                has_external=has_ext,
                external_path=device.android_data_root(pkg),
                external_mtime=mt,
                external_size_kb=size_kb,
                engines=engines,
                score=max(0, score),
                reasons=reasons,
                non_game=non_game,
            )
        )

    candidates.sort(key=lambda c: (-c.score, c.package))
    if only_game_like:
        candidates = [c for c in candidates if c.likely_game]

    # 只对"像游戏"的候选做目录结构分析，避免 150 个应用每个都 ls 一遍
    targets = [c for c in candidates if c.has_external and c.likely_game]
    if targets:
        report(92, "分析外部目录结构…")
        try:
            layout = device.external_layout([c.package for c in targets])
        except Exception:
            layout = {}
        for cand in targets:
            info = layout.get(cand.package) or {}
            cand.capability = classify_layout(
                info.get("top", []), info.get("files", [])
            )

    report(100, f"完成，{len(candidates)} 个候选")
    return candidates
