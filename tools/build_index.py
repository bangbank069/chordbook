"""สร้าง/อัปเดต index.json (ชื่อเพลง ศิลปิน ชื่อไฟล์รูปคอร์ด) สำหรับช่องค้นหา

ใช้:  python tools/build_index.py [index.json]
รันซ้ำได้: เพลงที่มีในไฟล์แล้วจะไม่ถูกดึงใหม่ จึงใช้อัปเดตเพลงใหม่หรือรันต่อจากที่ค้างไว้
เก็บเฉพาะข้อมูลสำหรับค้นหา ไม่เก็บเนื้อเพลงหรือรูปคอร์ด
"""
import html
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

SITE = "https://chordtabs.in.th"
MAX_PER_SECOND = 8   # จำกัดความถี่ ไม่ให้เป็นภาระเซิร์ฟเวอร์ของเว็บ
WORKERS = 4

lock = threading.Lock()
next_slot = 0.0
stop = threading.Event()


def fetch(path):
    global next_slot
    with lock:
        now = time.monotonic()
        wait = next_slot - now
        next_slot = max(now, next_slot) + 1 / MAX_PER_SECOND
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(SITE + path, headers={"User-Agent": "chordbook-indexer"})
    with urllib.request.urlopen(req, timeout=30) as res:
        return res.read().decode("utf-8", "replace")


def parse(song_id, page):
    """คืน [id, ชื่อเพลง, ศิลปิน, รูป] หรือ None ถ้าหน้านี้ไม่มีแผ่นคอร์ด (รูป 0 = <id>.png)"""
    img = re.search(r'id="divlyric">\s*<img[^>]*\ssrc="/img/nm/([^"]+)"', page)
    desc = re.search(r'name="description" content="([^"]*)"', page)
    if not img or not desc:
        return None
    meta = re.search(r"เพลง\s*(.*?)\s*-\s*ศิลปิน\s*(.*?)\s*\|", html.unescape(desc.group(1)))
    if not meta:
        return None
    name = img.group(1)
    if name == f"{song_id}.png":
        name = 0
    elif name.endswith(".png"):
        name = name[:-4]
    return [song_id, meta.group(1), meta.group(2), name]


def crawl_one(song_id):
    for attempt in range(3):
        if stop.is_set():
            return song_id, None, False
        try:
            return song_id, parse(song_id, fetch(f"/{song_id}/")), True
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return song_id, None, True
            if e.code in (403, 429):   # เว็บไม่ต้องการให้ดึงต่อ หยุดทั้งหมด
                print(f"HTTP {e.code} at {song_id}: stopping", flush=True)
                stop.set()
                return song_id, None, False
        except OSError:
            pass
        time.sleep(2 * (attempt + 1))
    return song_id, None, False


def save(path, songs):
    data = json.dumps([songs[k] for k in sorted(songs)], ensure_ascii=False, separators=(",", ":"))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(data)
    os.replace(tmp, path)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "index.json"
    songs = {}
    if os.path.exists(out):
        with open(out, encoding="utf-8") as f:
            songs = {row[0]: row for row in json.load(f)}

    ids = set()
    for name in ("sitemap.xml", "sitemap2.xml", "sitemap3.xml"):
        ids.update(int(i) for i in re.findall(r"<loc>\s*https://chordtabs\.in\.th/(\d+)/\s*<", fetch("/" + name)))
    todo = sorted(ids - songs.keys(), reverse=True)   # เพลงใหม่ก่อน
    print(f"sitemap {len(ids)} songs, have {len(songs)}, to fetch {len(todo)}", flush=True)

    done = failed = 0
    with ThreadPoolExecutor(WORKERS) as pool:
        for song_id, row, ok in pool.map(crawl_one, todo):
            done += 1
            failed = 0 if ok else failed + 1
            if failed >= 50 and not stop.is_set():
                print("50 failures in a row: stopping", flush=True)
                stop.set()
            if row:
                songs[song_id] = row
            if done % 1000 == 0:
                save(out, songs)
                print(f"{done}/{len(todo)} fetched, {len(songs)} indexed", flush=True)
    save(out, songs)
    print(f"finished: {len(songs)} songs" + (" (stopped early)" if stop.is_set() else ""), flush=True)


if __name__ == "__main__":
    main()
