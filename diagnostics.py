"""Read-only preflight for the local player. Never return storage paths or file contents."""

from collections import defaultdict
from stat import S_ISREG


def file_issues(folder, entry, *, thumbnail=True):
    """Match the stored original size and require a nonempty preview, without decoding."""
    issues = []
    for label, suffix in (("原文件", ""), ("缩略图", ".thumb.jpg")):
        if suffix and not thumbnail:
            continue
        try:
            info = (folder / (entry["filename"] + suffix)).stat()
        except FileNotFoundError:
            issues.append(label + "缺失")
        except OSError:
            issues.append(label + "无法访问")
        else:
            if not S_ISREG(info.st_mode) or info.st_size == 0:
                issues.append(label + "为空或无效")
            elif not suffix and info.st_size != entry["bytes"]:
                issues.append(label + "大小与入库时不符")
    return issues


def references(db, state, live, draft, only=None):
    """Index the saved scenes and both hall documents separately from the on-air snapshot."""
    uses = defaultdict(dict)

    def add(kind, mid, source):
        if mid and (not only or only == (kind, mid)):
            uses[kind, mid][source] = None

    scene = state["scene"]
    current = "当前播放清单 · " + scene["name"]
    add("music", scene.get("music_id"), current)
    add("music", state.get("music", {}).get("override"), "当前指定配乐")
    for item in scene["items"]:
        add("media", item["id"], current)
        add("music", item.get("music_id"), current)

    for kind, sql in (
        ("media", "SELECT scene, media AS mid FROM scene_items"),
        ("music", "SELECT id AS scene, music_id AS mid FROM scenes WHERE music_id IS NOT NULL "
                  "UNION ALL SELECT scene, music_id FROM scene_items WHERE music_id IS NOT NULL"),
    ):
        if only and only[0] != kind:
            continue
        query = f"SELECT DISTINCT r.mid, s.name, s.enabled FROM ({sql}) r JOIN scenes s ON r.scene=s.id"
        args = ()
        if only:
            query += " WHERE r.mid=?"
            args = (only[1],)
        for mid, name, enabled in db.execute(query + " ORDER BY s.id", args):
            add(kind, mid, ("场景 · " if enabled else "已停用场景 · ") + name)

    for prefix, config in (("已发布展厅", live), ("展厅草稿", draft)):
        if not config:
            continue
        add("media", config.get("logo"), prefix + " · 院标")
        for card in config["cards"]:
            for item in card["media"]:
                add("media", item["id"], prefix + " · " + card["title"])
    return {key: list(values) for key, values in uses.items()}


def preflight(folder, status, inventory, uses, free, quota):
    """Run file system work outside the SQLite transaction. All results are point-in-time."""
    issues = []
    screen, version = status["screen"], status["version"]
    report = screen["report"]

    def issue(area, name, detail, action, *, mid=None, refs=()):
        issues.append(dict(area=area, name=name, detail=detail, action=action, id=mid, refs=refs))

    if not screen["online"]:
        issue("screen", screen["name"], "未收到近期心跳", "确认播放端已打开并与本机配对，再重新检查。")
    elif version != report.get("version"):
        issue("screen", screen["name"], "大屏还未确认最新指令", "等待画面加载后复查，勿重复发送指令。")
    else:
        if report.get("fallback") or report.get("error"):
            issue("screen", screen["name"], report.get("error") or "正在显示保底画面",
                  "检查当前场景素材和播放端提示，修复后再确认实际画面。")
        if report.get("music", {}).get("error"):
            issue("screen", "背景音乐", report["music"]["error"], "在播放电脑确认本机音频权限和配乐文件。")

    total = sum(entry["bytes"] for entry in inventory)
    if free < 512 * 1024**2 or total >= quota:
        issue("disk", "存储空间", "已达到上传限制或磁盘余量不足", "先核对素材引用和备份，再安排清理或扩容。")

    broken = 0
    for entry in inventory:
        area, mid = entry["area"], entry["id"]
        refs = uses.get((area, mid), [])
        problems = file_issues(folder, entry, thumbnail=area == "media")
        if refs and not entry["enabled"]:
            problems.append("引用了已停用素材")
        if problems:
            broken += 1
            issue(area, entry["name"], "、".join(problems),
                  "请核对备份。也可重新上传并逐项替换引用，复核后再切换或发布。", mid=mid, refs=refs)
    return dict(checked=status["now"], version=version, total=len(inventory), broken=broken,
                used=total, quota=quota, free=free, issues=issues)
