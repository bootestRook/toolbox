import hashlib
import json
import os
import random
import re
import shutil
import threading
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path

import psutil
import sqlcipher3 as sql

RESOURCES = Path(__file__).resolve().parent / "ui"
CATALOG = json.loads((RESOURCES / "catalog.json").read_text(encoding="utf-8"))
CATALOG["portraits"] = json.loads(
    (RESOURCES / "portraits" / "index.json").read_text(encoding="utf-8")
)
ITEMS = CATALOG["items"]
GROUPS = CATALOG["groups"]
SLOT = re.compile(r"^(\d+)_Slot(\d+)\.db$", re.IGNORECASE)
DEFAULT_GAME = Path(__import__("os").environ.get("TRAVELER_dragon",r"D:\Steam\steamapps\common\DragonSword  Awakening"))
STAT_COLS = ["MAIN_STAT_CID"] + [f"SUB_STAT_CID{i}" for i in range(1, 6)]
INSTANCE_TABLES = ("tb_equipment", "tb_cook_item", "tb_gem", "tb_karma")
LIMIT = 2**31 - 1


def db_open(path, mode):
    db = sql.connect(
        path.as_uri() + "?mode=" + mode, uri=True, isolation_level=None, timeout=2
    )
    try:
        # Format reference: github.com/gfriloux/dragonsword-save-editor/blob/main/docs/encryption.md
        db.execute("PRAGMA key='13314374259236352028'")
        db.row_factory = sql.Row
        if not db.execute("PRAGMA cipher_version").fetchone():
            raise ValueError("未加载 SQLCipher。")
        return db
    except Exception:
        db.close()
        raise


def revision(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def number(value, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"请输入 {minimum:,} 至 {maximum:,} 之间的整数。")
    return value


def one_user(db):
    rows = db.execute("SELECT USER_DBID FROM tb_user LIMIT 2").fetchall()
    if len(rows) != 1:
        raise ValueError("此存档的玩家记录异常。")
    return rows[0][0]


def game_running():
    return any(
        (p.info["name"] or "").lower()
        in ("dsclient.exe", "dsclient-win64-shipping.exe")
        for p in psutil.process_iter(["name"], ad_value="")
    )


def fresh_id(db):
    # Game-created item IDs share a timestamp in their low word and a sequence above it.
    timestamp = int(time.time())
    ids = {
        r[0]
        for table in INSTANCE_TABLES
        for r in db.execute(
            f"SELECT ITEM_DBID FROM {table} WHERE (ITEM_DBID & 4294967295)=?",
            (timestamp,),
        )
    }
    serial = 0
    while True:
        item_id = ((0x1058000 + serial) << 32) | timestamp
        if item_id not in ids:
            return item_id
        serial += 1


def add_item(db, uid, cid, count):
    item = ITEMS.get(str(cid), {})
    kind = item.get("kind")
    number(count, 1, 1 if kind in ("gear", "gem", "karma") else LIMIT)
    if kind == "stack":
        old = db.execute(
            "SELECT STACK_CNT FROM tb_stackable_item WHERE USER_DBID=? AND ITEM_CID=?",
            (uid, cid),
        ).fetchone()
        total = number((old[0] if old else 0) + count, 1, LIMIT)
        db.execute(
            """INSERT INTO tb_stackable_item(USER_DBID,ITEM_CID,STACK_CNT) VALUES(?,?,?)
                      ON CONFLICT(USER_DBID,ITEM_CID) DO UPDATE SET STACK_CNT=excluded.STACK_CNT""",
            (uid, cid, total),
        )
    elif kind == "food":
        old = db.execute(
            """SELECT ITEM_DBID,STACK_CNT FROM tb_cook_item WHERE USER_DBID=? AND ITEM_CID=?
                            AND DELETED_DATE=0 AND SPECIAL_BUFF_CID1=0 AND SPECIAL_BUFF_CID2=0
                            ORDER BY ITEM_DBID LIMIT 1""",
            (uid, cid),
        ).fetchone()
        if old:
            db.execute(
                "UPDATE tb_cook_item SET STACK_CNT=? WHERE USER_DBID=? AND ITEM_DBID=?",
                (number(old[1] + count, 1, LIMIT), uid, old[0]),
            )
        else:
            db.execute(
                "INSERT INTO tb_cook_item(USER_DBID,ITEM_DBID,ITEM_CID,STACK_CNT,CREATED_DATE) VALUES(?,?,?,?,?)",
                (uid, fresh_id(db), cid, count, int(time.time())),
            )
    elif kind == "gear":
        stats = [
            random.choice(GROUPS[group])[0] if group else 0 for group in item["groups"]
        ]
        db.execute(
            f"INSERT INTO tb_equipment(USER_DBID,ITEM_DBID,ITEM_CID,{','.join(STAT_COLS)}) VALUES(?,?,?,?,?,?,?,?,?)",
            (uid, fresh_id(db), cid, *stats),
        )
    elif kind == "gem":
        db.execute(
            "INSERT INTO tb_gem(USER_DBID,ITEM_DBID,ITEM_CID,STAT_INFO_CID) VALUES(?,?,?,?)",
            (uid, fresh_id(db), cid, random.choice(item["rolls"])),
        )
    elif kind == "karma":
        db.execute(
            "INSERT INTO tb_karma(USER_DBID,ITEM_DBID,ITEM_CID) VALUES(?,?,?)",
            (uid, fresh_id(db), cid),
        )
    else:
        raise ValueError("这个条目不能直接加入背包。")


def edit_gear(db, uid, change):
    if not re.fullmatch(r"[0-9]{1,19}", str(change.get("id", ""))):
        raise ValueError("装备实例编号无效。")
    row = db.execute(
        "SELECT * FROM tb_equipment WHERE USER_DBID=? AND ITEM_DBID=? AND DELETED_DATE=0",
        (uid, str(change["id"])),
    ).fetchone()
    if row is None:
        raise ValueError("装备已经不在当前背包中。")
    item = ITEMS.get(str(row["ITEM_CID"]), {})
    if item.get("kind") != "gear":
        raise ValueError("本版本缺少此装备的词条数据。")
    level = number(change["level"], 0, item["maxLevel"])
    lock = number(change["locked"], 0, 1)
    stats = change.get("stats")
    if not isinstance(stats, list) or len(stats) != len(STAT_COLS):
        raise ValueError("装备词条数量有误。")
    for value, column, group in zip(stats, STAT_COLS, item["groups"]):
        if type(value) is not int or (
            value != row[column] and value not in {r[0] for r in GROUPS.get(group, [])}
        ):
            raise ValueError("该词条不在此装备的对应槽位中。")
    # Starting a different level resets the progress within that level.
    exp = row["EXP"] if row["ENCHANT_LEVEL"] == level else 0
    assignments = ",".join(col + "=?" for col in STAT_COLS)
    db.execute(
        f"UPDATE tb_equipment SET ENCHANT_LEVEL=?,EXP=?,IS_LOCK=?,{assignments} WHERE USER_DBID=? AND ITEM_DBID=?",
        (level, exp, lock, *stats, uid, row["ITEM_DBID"]),
    )


class SaveLibrary:
    def __init__(self, game=DEFAULT_GAME, backup_root=None):
        self.game = Path(game)
        self.backup_root = (
            backup_root or Path(os.environ["LOCALAPPDATA"]) / "龙之剑修改器" / "备份"
        )
        self.paths = {}
        self.mutex = threading.RLock()

    def register(self, path):
        path = path.resolve(strict=True)
        match = SLOT.fullmatch(path.name)
        if not match or not path.is_file():
            raise ValueError("请选择游戏的“账号_Slot数字.db”存档。")
        key = hashlib.sha256(os.fsencode(str(path).casefold())).hexdigest()[:20]
        with self.mutex:
            self.paths[key] = path
        return key

    def slots(self):
        with self.mutex:
            root = self.game / "DS" / "Saved" / "SaveGames"
            for path in sorted(root.glob("*/*_Slot*.db")):
                if SLOT.fullmatch(path.name):
                    self.register(path)
            return [
                {
                    "key": k,
                    "account": SLOT.fullmatch(p.name)[1],
                    "slot": SLOT.fullmatch(p.name)[2],
                    "path": str(p),
                }
                for k, p in self.paths.items()
                if p.is_file()
            ]

    def backup_dir(self, key):
        path = self.paths[key]
        return self.backup_root / (path.stem + "_" + key[:8])

    def snapshot(self, key):
        with self.mutex:
            path = self.paths[key]
            with closing(db_open(path, "ro")) as db:
                db.execute("BEGIN")
                uid = one_user(db)
                if db.execute("PRAGMA journal_mode").fetchone()[0] == "wal":
                    raise ValueError(
                        "当前存档使用 WAL 模式，请先在游戏内完成保存并退出。"
                    )
                wallet = {
                    str(cid): amount
                    for cid, amount in db.execute(
                        "SELECT ITEM_CID,AMOUNT FROM tb_currency WHERE USER_DBID=?",
                        (uid,),
                    )
                }
                counts = {}
                for table, column, active in [
                    ("tb_stackable_item", "SUM(STACK_CNT)", ""),
                    ("tb_cook_item", "SUM(STACK_CNT)", "AND DELETED_DATE=0"),
                    *(
                        (t, "COUNT(*)", "AND DELETED_DATE=0")
                        for t in ("tb_equipment", "tb_gem", "tb_karma")
                    ),
                ]:
                    for cid, count in db.execute(
                        f"SELECT ITEM_CID,{column} FROM {table} WHERE USER_DBID=? {active} GROUP BY ITEM_CID",
                        (uid,),
                    ):
                        counts[str(cid)] = counts.get(str(cid), 0) + count
                roster = dict(
                    db.execute(
                        "SELECT CHARACTER_CID, LEVEL FROM tb_character WHERE USER_DBID=? ORDER BY CHARACTER_CID",
                        (uid,),
                    )
                )
                equipped = {}
                for row in db.execute(
                    "SELECT * FROM tb_equip_mount WHERE USER_DBID=?", (uid,)
                ):
                    for col in (
                        "ACC_HEAD",
                        "ACC_CHEST",
                        "ACC_LEG",
                        "ACC_HAND",
                        "ACC_FOOT",
                        "TALISMAN_1",
                        "TALISMAN_2",
                    ):
                        if row[col]:
                            equipped[row[col]] = (
                                row["CHARACTER_CID"],
                                col.removeprefix("ACC_"),
                            )
                            roster.setdefault(row["CHARACTER_CID"], None)
                gear = [
                    {
                        "id": str(r["ITEM_DBID"]),
                        "cid": r["ITEM_CID"],
                        "level": r["ENCHANT_LEVEL"],
                        "locked": r["IS_LOCK"],
                        "wearer": equipped[r["ITEM_DBID"]][0]
                        if r["ITEM_DBID"] in equipped
                        else None,
                        "slot": equipped[r["ITEM_DBID"]][1]
                        if r["ITEM_DBID"] in equipped
                        else None,
                        "stats": [r[c] for c in STAT_COLS],
                    }
                    for r in db.execute(
                        "SELECT * FROM tb_equipment WHERE USER_DBID=? AND DELETED_DATE=0 ORDER BY ITEM_CID,ITEM_DBID",
                        (uid,),
                    )
                ]
                stamp = revision(path)
            return {
                "key": key,
                "revision": stamp,
                "wallet": wallet,
                "counts": counts,
                "gear": gear,
                "roster": [
                    {"cid": cid, "level": level} for cid, level in roster.items()
                ],
            }

    def apply(self, key, stamp, change):
        with self.mutex:
            path = self.paths[key]
            if game_running():
                raise ValueError("请先在游戏内保存并退出，再写入存档。")
            with closing(db_open(path, "rw")) as db:
                if db.execute("PRAGMA journal_mode").fetchone()[0] != "delete":
                    raise ValueError("存档日志模式与此版本不符，无法创建一致的备份。")
                db.execute("BEGIN EXCLUSIVE")
                if revision(path) != stamp:
                    raise ValueError("存档已发生变化。请刷新存档后重新编辑。")
                uid = one_user(db)
                # In a rollback-journal transaction the original file is the backup source.
                # Copy before any dirty page can spill to it.
                folder = self.backup_dir(key)
                folder.mkdir(parents=True, exist_ok=True)
                backup = folder / (
                    datetime.now().strftime("%Y%m%d-%H%M%S-%f") + "_" + path.name
                )
                staged_backup = backup.with_suffix(".part")
                try:
                    with path.open("rb") as source, staged_backup.open("xb") as target:
                        shutil.copyfileobj(source, target)
                        target.flush()
                        os.fsync(target.fileno())
                    if revision(staged_backup) != stamp:
                        raise ValueError("备份校验失败，请重新打开存档。")
                    staged_backup.rename(backup)
                finally:
                    staged_backup.unlink(missing_ok=True)
                try:
                    action = change.get("action")
                    if action == "currency":
                        cid = number(change["cid"], 1, LIMIT)
                        value = number(change["amount"], 0, LIMIT)
                        if (
                            db.execute(
                                "UPDATE tb_currency SET AMOUNT=? WHERE USER_DBID=? AND ITEM_CID=?",
                                (value, uid, cid),
                            ).rowcount
                            != 1
                        ):
                            raise ValueError("找不到这条货币记录。")
                    elif action == "add":
                        add_item(
                            db, uid, number(change["cid"], 1, LIMIT), change["count"]
                        )
                    elif action == "gear":
                        edit_gear(db, uid, change)
                    else:
                        raise ValueError("未知操作。")
                    if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                        raise ValueError("存档完整性检查失败。")
                    db.commit()
                except Exception:
                    db.rollback()
                    backup.unlink(missing_ok=True)
                    raise
            return {"state": self.snapshot(key), "backup": str(backup)}
