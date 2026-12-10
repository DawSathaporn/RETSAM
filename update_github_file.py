import os
import re
import time as pytime
import requests
from datetime import datetime, date, timedelta, timezone
from github import Github, GithubException

# ==========================
# KONFIGURASI UTAMA
# ==========================
GITHUB_TOKEN = os.getenv('GITHUB_PAT')  # Ambil dari environment variable

# Sumber konten (tanpa footer). Kita akan tambahkan footer sendiri.
SOURCE_URL   = "https://raw.githubusercontent.com/Xaffin/-/refs/heads/main/%E0%B8%A3%E0%B9%88%E0%B8%B3%E0%B8%A3%E0%B8%A7%E0%B8%A2"

# REPO tujuan (Format: "username/repository")
DEST_REPOS = [
    "DawSathaporn/ARIJANU",
    "DawSathaporn/ARIFEBRU",
    "DawSathaporn/RETMA",
    "DawSathaporn/RILAP",
    "DawSathaporn/AIM",
    "DawSathaporn/NIJU",
    "DawSathaporn/LIJU",
    "DawSathaporn/SUTSUGA",
    "DawSathaporn/BERSEPTEM",
    "DawSathaporn/BEROKTO",
    "DawSathaporn/BERNOVEM",
    "DawSathaporn/BERDESEM",
]
GIT_BRANCH   = "main"
COMMIT_MSG   = "Auto update: Sync playlist from source + footer update"
SLEEP_BETWEEN_COMMITS_SEC = 0.7

# Mode expired per FILE NAME (bukan per repo)
EXPIRE_HOUR_LOCAL = 13    # 13:00 WIB
EXPIRE_MINUTE_LOCAL = 0

# Saat expired (global), kita bisa tulis marker ini (opsional)
SYNC_DISABLED_MARKER = ".SYNC_DISABLED"
HONOR_MARKER_EVEN_BEFORE_EXPIRY = False  # set True jika ingin hormati marker walau belum expired

# ==========================
# UTIL TANGGAL & WIB
# ==========================
JAKARTA_TZ = timezone(timedelta(hours=7))

def now_jakarta() -> datetime:
    return datetime.now(tz=JAKARTA_TZ)

def expiry_cutoff(dt: date) -> datetime:
    """Expire pada Hari-H pukul EXPIRE_HOUR_LOCAL:EXPIRE_MINUTE_LOCAL WIB."""
    return datetime(dt.year, dt.month, dt.day, EXPIRE_HOUR_LOCAL, EXPIRE_MINUTE_LOCAL, tzinfo=JAKARTA_TZ)

# ==========================
# PARSER TANGGAL DARI NAMA (FILE)
# ==========================
ID_MONTHS = {
    "JANUARI": 1, "FEBRUARI": 2, "MARET": 3, "APRIL": 4, "MEI": 5, "JUNI": 6,
    "JULI": 7, "AGUSTUS": 8, "SEPTEMBER": 9, "OKTOBER": 10, "NOVEMBER": 11, "DESEMBER": 12
}

def parse_date_from_name(name: str) -> date | None:
    """
    Coba berbagai pola tanggal di NAMA FILE:
    1) DC21NOVEMBER2025 / 21NOVEMBER2025 (DD<BULAN_ID>YYYY) -- case-insensitive
    2) 21-11-2025 | 21_11_2025 | 21.11.2025 | 21/11/2025
    3) 2025-11-21 | 2025_11_21
    4) 8 digit rapat: YYYYMMDD atau DDMMYYYY
    """
    name = name.upper()

    # Pola 1
    m = re.search(r'(\d{1,2})(JANUARI|FEBRUARI|MARET|APRIL|MEI|JUNI|JULI|AGUSTUS|SEPTEMBER|OKTOBER|NOVEMBER|DESEMBER)(\d{4})', name, re.IGNORECASE)
    if m:
        dd = int(m.group(1))
        mm = ID_MONTHS[m.group(2).upper()]
        yyyy = int(m.group(3))
        try:
            return date(yyyy, mm, dd)
        except ValueError:
            pass

    # Pola 2: DD[-_./]MM[-_./]YYYY
    m = re.search(r'(\d{1,2})[-_./](\d{1,2})[-_./](\d{4})', name)
    if m:
        dd = int(m.group(1)); mm = int(m.group(2)); yyyy = int(m.group(3))
        try:
            return date(yyyy, mm, dd)
        except ValueError:
            pass

    # Pola 3: YYYY[-_./]MM[-_./]DD
    m = re.search(r'(\d{4})[-_./](\d{1,2})[-_./](\d{1,2})', name)
    if m:
        yyyy = int(m.group(1)); mm = int(m.group(2)); dd = int(m.group(3))
        try:
            return date(yyyy, mm, dd)
        except ValueError:
            pass

    # Pola 4: 8 digit rapat
    m = re.search(r'(\d{8})', name)
    if m:
        digits = m.group(1)
        # Coba YYYYMMDD
        try:
            yyyy = int(digits[0:4]); mm = int(digits[4:6]); dd = int(digits[6:8])
            return date(yyyy, mm, dd)
        except ValueError:
            pass
        # Coba DDMMYYYY
        try:
            dd  = int(digits[0:2]); mm = int(digits[2:4]); yyyy = int(digits[4:8])
            return date(yyyy, mm, dd)
        except ValueError:
            pass

    return None

def is_expired_by_name(name: str) -> bool:
    """
    True jika sekarang (WIB) >= Hari-H 13:00, berdasar tanggal yang ditemukan di NAMA FILE.
    Contoh nama: DC21OKTOBER2025 → expired mulai 21-10-2025 13:00 WIB.
    """
    dt = parse_date_from_name(name)
    if not dt:
        print(f"⚠️  Tidak menemukan tanggal di nama '{name}'. Lewati expiry per-file.")
        return False
    cutoff = expiry_cutoff(dt)
    now_ = now_jakarta()
    print(f"ℹ️  File date = {dt.isoformat()} | Cutoff = {cutoff.isoformat()} | Now = {now_.isoformat()}")
    return now_ >= cutoff

# ==========================
# FOOTER & TEMPLATE
# ==========================
FOOTER_REGEX = r'(?mi)^\s*#EXTM3U\s+billed-msg="[^"]+"\s*$'

def generate_footer(dest_file_path: str, expired: bool) -> str:
    if expired:
        return '#EXTM3U billed-msg="MASA BERLAKU HABIS| lynk.id/magelife😎"'
    return f'#EXTM3U billed-msg="😎{dest_file_path}| lynk.id/magelife😎"'

def strip_footer(text: str) -> str:
    return re.sub(FOOTER_REGEX, '', text).strip()

def add_footer(text: str, dest_file_path: str, expired: bool) -> str:
    cleaned = strip_footer(text)
    return f"{cleaned}\n\n{generate_footer(dest_file_path, expired)}\n"

def build_expired_playlist_block() -> str:
    return (
        '#EXTINF:-1 group-logo="https://i.imgur.com/aVBedkE.jpeg",🔰 MAGELIFE OFFICIAL\n\n'
        '#EXTINF:-1 tvg-id="Iheart80s" tvg-name="Iheart80s" tvg-logo="https://i.imgur.com/CctbVah.jpeg" group-title="🔰 MAGELIFE OFFICIAL", MASA BERLAKU HABIS\n'
        'https://iheart-iheart80s-1-us.roku.wurl.tv/playlist.m3u8\n\n'
        '#EXTINF:-1 group-logo="https://i.imgur.com/XXQ2pQ3.jpeg", ❌ MASA BERLAKU HABIS\n\n'
        '#EXTINF:-1 tvg-id="Iheart80s" tvg-name="Iheart80s" tvg-logo="https://i.imgur.com/XXQ2pQ3.jpeg" group-title="❌ MASA BERLAKU HABIS", MASA BERLAKU HABIS\n'
        'https://iheart-iheart80s-1-us.roku.wurl.tv/playlist.m3u8\n\n'
        '#EXTINF:-1 group-logo="https://i.imgur.com/XXQ2pQ3.jpeg", ❌ MASA BERLAKU HABIS OM\n\n'
        '#EXTINF:-1 tvg-id="Iheart80s" tvg-name="Iheart80s" tvg-logo="https://i.imgur.com/XXQ2pQ3.jpeg" group-title="❌ MASA BERLAKU HABIS OM", MASA BERLAKU HABIS\n'
        'https://iheart-iheart80s-1-us.roku.wurl.tv/playlist.m3u8\n\n'
        '#EXTINF:-1 group-logo="https://i.imgur.com/XXQ2pQ3.jpeg", ❌ MASA BERLAKU HABIS TANTE\n\n'
        '#EXTINF:-1 tvg-id="Iheart80s" tvg-name="Iheart80s" tvg-logo="https://i.imgur.com/XXQ2pQ3.jpeg" group-title="❌ MASA BERLAKU HABIS TANTE", MASA BERLAKU HABIS\n'
        'https://iheart-iheart80s-1-us.roku.wurl.tv/playlist.m3u8\n\n'
        '#EXTINF:-1 group-logo="https://i.imgur.com/bjfYe6g.jpeg", ✅ SILAHKAN RE ORDER\n\n'
        '#EXTINF:-1 tvg-id="Iheart80s" tvg-name="Iheart80s" tvg-logo="https://i.imgur.com/bjfYe6g.jpeg" group-title="✅ SILAHKAN RE ORDER", SILAHKAN RE ORDER\n'
        'https://iheart-iheart80s-1-us.roku.wurl.tv/playlist.m3u8\n\n'
        '#EXTINF:-1 group-logo="https://i.imgur.com/bjfYe6g.jpeg", ✅SILAHKAN RE ORDER OM\n\n'
        '#EXTINF:-1 tvg-id="Iheart80s" tvg-name="Iheart80s" tvg-logo="https://i.imgur.com/bjfYe6g.jpeg" group-title="✅ SILAHKAN RE ORDER OM", SILAHKAN RE ORDER\n'
        'https://iheart-iheart80s-1-us.roku.wurl.tv/playlist.m3u8\n\n'
        '#EXTINF:-1 group-logo="https://i.imgur.com/bjfYe6g.jpeg", ✅SILAHKAN RE ORDER TANTE\n\n'
        '#EXTINF:-1 tvg-id="Iheart80s" tvg-name="Iheart80s" tvg-logo="https://i.imgur.com/bjfYe6g.jpeg" group-title="✅ SILAHKAN RE ORDER TANTE", SILAHKAN RE ORDER\n'
        'https://iheart-iheart80s-1-us.roku.wurl.tv/playlist.m3u8\n\n'
        '#EXTINF:-1 group-logo="https://i.imgur.com/bjfYe6g.jpeg", 📲 Wa 082219213334\n\n'
        '#EXTINF:-1 tvg-id="Iheart80s" tvg-name="Iheart80s" tvg-logo="https://i.imgur.com/bjfYe6g.jpeg" group-title="📲 Wa 082219213334", SILAHKAN RE ORDER\n'
        'https://iheart-iheart80s-1-us.roku.wurl.tv/playlist.m3u8\n\n'
        '#EXTINF:-1 group-logo="https://i.imgur.com/bjfYe6g.jpeg", 📲 Wa 082219213334 order\n\n'
        '#EXTINF:-1 tvg-id="Iheart80s" tvg-name="Iheart80s" tvg-logo="https://i.imgur.com/bjfYe6g.jpeg" group-title="📲 Wa 082219213334 order", SILAHKAN RE ORDER\n'
        'https://iheart-iheart80s-1-us.roku.wurl.tv/playlist.m3u8\n\n'
        '#EXTINF:-1 group-logo="https://i.imgur.com/PJ9tRpK.jpeg",✅ ORDER LYNK\n\n'
        '#EXTINF:-1 tvg-id="Iheart80s" tvg-name="Iheart80s" tvg-logo="https://i.imgur.com/PJ9tRpK.jpeg" group-title="✅ ORDER LYNK", ORDER LYNK\n'
        'https://iheart-iheart80s-1-us.roku.wurl.tv/playlist.m3u8\n\n'
        '#EXTINF:-1 group-logo="https://i.imgur.com/PJ9tRpK.jpeg",✅ https://lynk.id/magelife\n\n'
        '#EXTINF:-1 tvg-id="Iheart80s" tvg-name="Iheart80s" tvg-logo="https://i.imgur.com/PJ9tRpK.jpeg" group-title="✅ https://lynk.id/magelife", ORDER SHOPEE\n'
        'https://iheart-iheart80s-1-us.roku.wurl.tv/playlist.m3u8\n\n'
        '#EXTINF:-1 group-logo="https://i.imgur.com/PJ9tRpK.jpeg", ✅ORDER SHOPEE \n\n'
        '#EXTINF:-1 tvg-id="Iheart80s" tvg-name="Iheart80s" tvg-logo="https://i.imgur.com/EWttwBZ.jpeg" group-title="✅ ORDER SHOPEE", ORDER LYNK\n'
        'https://iheart-iheart80s-1-us.roku.wurl.tv/playlist.m3u8\n\n'
        '#EXTINF:-1 group-logo="https://i.imgur.com/PJ9tRpK.jpeg", ✅ https://shorturl.at/1r9BB\n\n'
        '#EXTINF:-1 tvg-id="Iheart80s" tvg-name="Iheart80s" tvg-logo="https://i.imgur.com/EWttwBZ.jpeg" group-title="✅ https://shorturl.at/1r9BB", ORDER LYNK\n'
        'https://iheart-iheart80s-1-us.roku.wurl.tv/playlist.m3u8\n'
    )

# ==========================
# AMBIL KONTEN (HANYA SAAT BELUM EXPIRED)
# ==========================
def get_source_content() -> str | None:
    try:
        print(f"Mengambil konten dari: {SOURCE_URL} ...")
        headers = {"User-Agent": "MagelifeSync/1.0 (+https://lynk.id/magelife)"}
        r = requests.get(SOURCE_URL, timeout=30, headers=headers)
        r.raise_for_status()
        print("✅ Konten berhasil diambil.")
        return r.text
    except requests.exceptions.RequestException as e:
        print(f"❌ Gagal mengambil konten sumber: {e}")
        return None

# ==========================
# GITHUB HELPER
# ==========================
def ensure_marker(repo):
    """Buat marker global kalau ingin mengunci sync (opsional)."""
    try:
        repo.get_contents(SYNC_DISABLED_MARKER, ref=GIT_BRANCH)
        print(f"ℹ️  Marker {SYNC_DISABLED_MARKER} sudah ada.")
    except GithubException as e:
        if getattr(e, "status", None) == 404:
            print(f"📝 Membuat marker {SYNC_DISABLED_MARKER} ...")
            repo.create_file(
                path=SYNC_DISABLED_MARKER,
                message="Mark: sync disabled (manual/opsional)",
                content=f"Marked at {now_jakarta().isoformat()} WIB\n",
                branch=GIT_BRANCH
            )
            print("✅ Marker dibuat.")
        else:
            print(f"⚠️  Tidak bisa cek/buat marker: {e}")

def repo_has_marker(repo) -> bool:
    try:
        repo.get_contents(SYNC_DISABLED_MARKER, ref=GIT_BRANCH)
        return True
    except GithubException:
        return False

# ==========================
# TEMUKAN FILE BERTANGGAL DI SELURUH REPOSITORY
# ==========================
def discover_target_files(repo) -> list[str]:
    """
    Membaca seluruh tree repository (termasuk subfolder), lalu mengambil
    file yang nama/path-nya mengandung tanggal yang dikenali parser.
    Prefix tidak perlu ditentukan karena bisa berbeda dalam satu repo.
    """
    branch = repo.get_branch(GIT_BRANCH)
    tree = repo.get_git_tree(branch.commit.sha, recursive=True)
    targets = []

    for item in tree.tree:
        if item.type != "blob":
            continue
        if parse_date_from_name(item.path) is not None:
            targets.append(item.path)

    return sorted(targets)

# ==========================
# UPDATE FILE PER ITEM
# ==========================
def update_single_file(repo, dest_file_path: str, base_content_no_footer: str, force_expired: bool | None = None) -> str:
    """Update satu file pada repository yang sedang diproses."""
    expired_now = is_expired_by_name(dest_file_path) if force_expired is None else force_expired

    content_body = build_expired_playlist_block() if expired_now else base_content_no_footer
    new_content_with_footer = add_footer(content_body, dest_file_path, expired_now)

    print(f"\n🟦 [{repo.full_name}] Memproses: {dest_file_path} (expired={expired_now})")

    try:
        contents = repo.get_contents(dest_file_path, ref=GIT_BRANCH)
        old_text = contents.decoded_content.decode("utf-8")
        old_no_footer = strip_footer(old_text)

        if old_no_footer.strip() == content_body.strip():
            print("➡️  Tidak ada perubahan, skip.")
            return "unchanged"

        repo.update_file(
            path=contents.path,
            message=COMMIT_MSG,
            content=new_content_with_footer,
            sha=contents.sha,
            branch=GIT_BRANCH
        )
        print("✅ File berhasil di-update!")
        return "updated"

    except GithubException as e:
        if getattr(e, "status", None) == 404:
            print("⚠️ File tidak ditemukan saat dibaca; dilewati agar tidak membuat file yang tidak ada.")
            return "missing"
        print(f"❌ Error API GitHub pada {dest_file_path}: {e}")
        return "error"
    except Exception as e:
        print(f"❌ Error tak terduga pada {dest_file_path}: {e}")
        return "error"

# ==========================
# MAIN
# ==========================
def main():
    if not GITHUB_TOKEN:
        raise SystemExit("❌ Environment variable GITHUB_PAT belum diatur.")

    g = Github(GITHUB_TOKEN, per_page=100)

    # Ambil sumber satu kali agar semua repository menerima konten yang sama.
    src = get_source_content()
    if src is None:
        raise SystemExit("❌ Gagal mengambil sumber. Tidak ada repository yang diubah.")
    base_no_footer = strip_footer(src)

    totals = {"updated": 0, "unchanged": 0, "missing": 0, "error": 0}
    repo_failures = []

    print(f"\n🚀 Memulai sinkronisasi ke {len(DEST_REPOS)} repository...")

    for repo_index, repo_name in enumerate(DEST_REPOS, start=1):
        print("\n" + "=" * 70)
        print(f"📦 [{repo_index}/{len(DEST_REPOS)}] Repository: {repo_name}")
        print("=" * 70)

        try:
            repo = g.get_repo(repo_name)

            force_expired = None
            if HONOR_MARKER_EVEN_BEFORE_EXPIRY and repo_has_marker(repo):
                print(f"⛔ Marker {SYNC_DISABLED_MARKER} ditemukan; file akan diperlakukan expired.")
                force_expired = True

            target_files = discover_target_files(repo)
            print(f"📁 Ditemukan {len(target_files)} file bertanggal.")

            if not target_files:
                print("⚠️ Tidak ada file bertanggal yang cocok. Repository dilewati.")
                continue

            for file_index, file_path in enumerate(target_files, start=1):
                print(f"\n({file_index}/{len(target_files)}) {file_path}")
                result = update_single_file(repo, file_path, base_no_footer, force_expired=force_expired)
                totals[result] += 1
                pytime.sleep(SLEEP_BETWEEN_COMMITS_SEC)

            print(f"\n✅ Selesai: {repo_name}")

        except GithubException as e:
            print(f"❌ Repository gagal diproses: {repo_name} | {e}")
            repo_failures.append(repo_name)
            totals["error"] += 1
            continue
        except Exception as e:
            print(f"❌ Error pada repository {repo_name}: {e}")
            repo_failures.append(repo_name)
            totals["error"] += 1
            continue

    print("\n" + "=" * 70)
    print("🏁 SINKRONISASI SELESAI")
    print(f"Repository target : {len(DEST_REPOS)}")
    print(f"File diperbarui   : {totals['updated']}")
    print(f"Tidak berubah     : {totals['unchanged']}")
    print(f"File dilewati     : {totals['missing']}")
    print(f"Error             : {totals['error']}")
    if repo_failures:
        print("Repository gagal  : " + ", ".join(repo_failures))
    print("=" * 70)

    g.close()

if __name__ == "__main__":
    main()
