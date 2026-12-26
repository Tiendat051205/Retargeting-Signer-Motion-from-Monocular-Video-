#!/usr/bin/env python3
"""Find Vimeo embeds on Vietnamese sign-language dictionary pages.

The start URL may be a dictionary listing (the crawler follows its pagination
and visits each /tu-ngu/ entry) or a single /tu-ngu/ detail page.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urljoin, urlparse, urlunparse
from urllib.request import Request, urlopen


SITE_DOMAIN = "tudienngonngukyhieu.com"
VIMEO_ID_RE = re.compile(r"player\.vimeo\.com/video/(\d+)", re.IGNORECASE)
DETAIL_PATH_RE = re.compile(r"^/tu-ngu/[^/]+/?$")


class LinkParser(HTMLParser):
    """Collect anchor links and Vimeo iframe sources from one HTML response."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self.embed_sources: list[str] = []
        self._anchor_href: str | None = None
        self._anchor_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "a" and attributes.get("href"):
            self._anchor_href = attributes["href"] or ""
            self._anchor_text = []

        if tag in {"iframe", "embed", "source"}:
            for key in ("src", "data-src", "data-original"):
                value = attributes.get(key)
                if value and "vimeo.com" in value.lower():
                    self.embed_sources.append(value)

    def handle_data(self, data: str) -> None:
        if self._anchor_href is not None:
            self._anchor_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._anchor_href is not None:
            text = " ".join(" ".join(self._anchor_text).split())
            self.links.append((self._anchor_href, text))
            self._anchor_href = None
            self._anchor_text = []


def is_on_site(url: str) -> bool:
    hostname = (urlparse(url).hostname or "").lower()
    return hostname == SITE_DOMAIN or hostname.endswith("." + SITE_DOMAIN)


def fetch_html(url: str, timeout: float) -> str:
    request = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; text-to-gloss-nlp/1.0)",
            "Referer": f"https://{SITE_DOMAIN}/",
        },
    )
    with urlopen(request, timeout=timeout) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="replace")


def listing_page_links(page_url: str, parser: LinkParser) -> set[str]:
    """Find same-list pagination URLs such as ?page=2."""
    current = urlparse(page_url)
    found: set[str] = set()
    for href, _ in parser.links:
        candidate = urljoin(page_url, href)
        parsed = urlparse(candidate)
        query = parse_qs(parsed.query)
        if (
            is_on_site(candidate)
            and parsed.path.rstrip("/") == current.path.rstrip("/")
            and query.get("page", [""])[0].isdigit()
        ):
            found.add(candidate)
    return found


def detail_page_links(page_url: str, parser: LinkParser) -> set[str]:
    found: set[str] = set()
    for href, _ in parser.links:
        candidate = urljoin(page_url, href)
        parsed = urlparse(candidate)
        if is_on_site(candidate) and DETAIL_PATH_RE.fullmatch(parsed.path):
            # Fragments and tracking query strings do not identify another entry.
            found.add(urlunparse(parsed._replace(query="", fragment="")))
    return found


def collect_video_urls(
    start_url: str,
    delay: float,
    timeout: float,
    max_listing_pages: int,
) -> tuple[set[str], int, int]:
    parsed_start = urlparse(start_url)
    if not is_on_site(start_url) or parsed_start.scheme not in {"http", "https"}:
        raise ValueError(f"Start URL must be an HTTP(S) URL on {SITE_DOMAIN}.")

    if DETAIL_PATH_RE.fullmatch(parsed_start.path):
        detail_pages = {urlunparse(parsed_start._replace(query="", fragment=""))}
        listing_pages: set[str] = set()
    else:
        listing_pages = {start_url}
        detail_pages = set()
        pending = [start_url]
        visited_listing_pages = 0

        while pending and len(listing_pages) <= max_listing_pages:
            page_url = pending.pop(0)
            visited_listing_pages += 1
            print(
                f"Đang đọc danh sách {visited_listing_pages}: {page_url}",
                flush=True,
            )
            try:
                html = fetch_html(page_url, timeout)
            except (HTTPError, URLError, TimeoutError) as exc:
                print(f"Lỗi khi đọc trang danh sách {page_url}: {exc}", file=sys.stderr)
                continue

            parser = LinkParser()
            parser.feed(html)
            new_details = detail_page_links(page_url, parser)
            detail_pages.update(new_details)

            new_pages = 0
            for next_page in listing_page_links(page_url, parser):
                if next_page not in listing_pages and len(listing_pages) < max_listing_pages:
                    listing_pages.add(next_page)
                    pending.append(next_page)
                    new_pages += 1
            print(
                f"  Tìm thấy {len(new_details)} link trang từ; thêm {new_pages} trang phân trang.",
                flush=True,
            )
            if pending and delay:
                time.sleep(delay)

    video_urls: set[str] = set()
    for index, page_url in enumerate(sorted(detail_pages), start=1):
        print(
            f"Đang quét Vimeo {index}/{len(detail_pages)}: {page_url}",
            flush=True,
        )
        try:
            html = fetch_html(page_url, timeout)
        except (HTTPError, URLError, TimeoutError) as exc:
            print(f"Lỗi khi đọc trang từ {page_url}: {exc}", file=sys.stderr)
            continue

        parser = LinkParser()
        parser.feed(html)
        sources = parser.embed_sources + [html]
        for source in sources:
            for video_id in VIMEO_ID_RE.findall(source):
                video_urls.add(f"https://player.vimeo.com/video/{video_id}")

        if index < len(detail_pages) and delay:
            time.sleep(delay)

    return video_urls, len(listing_pages), len(detail_pages)


def upload_video_stream(
    video_url: str,
    referer: str,
    remote: str,
    folder_id: str,
) -> tuple[bool, str]:
    """Mux Vimeo streams to stdout with ffmpeg, then pipe them to Google Drive."""
    metadata_result = subprocess.run(
        [
            "yt-dlp",
            "--no-warnings",
            "--no-playlist",
            "--format",
            "bestvideo+bestaudio/best",
            "--referer",
            referer,
            "--dump-single-json",
            video_url,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if metadata_result.returncode:
        print(metadata_result.stderr.strip(), file=sys.stderr)
        return False, ""

    try:
        metadata = json.loads(metadata_result.stdout)
    except json.JSONDecodeError as exc:
        print(f"Không đọc được metadata từ yt-dlp: {exc}", file=sys.stderr)
        return False, ""
    filename = f"{metadata.get('id') or VIMEO_ID_RE.search(video_url).group(1)}.mkv"

    requested_formats = metadata.get("requested_formats") or [metadata]
    ffmpeg_command = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error"]
    output_maps: list[str] = []
    mapped_video = False
    mapped_audio = False
    for input_index, media_format in enumerate(requested_formats):
        media_url = media_format.get("url")
        if not media_url:
            print("Metadata yt-dlp không có URL luồng media.", file=sys.stderr)
            return False, filename

        headers = dict(media_format.get("http_headers") or {})
        headers["Referer"] = referer
        safe_headers = [
            f"{key}: {value}"
            for key, value in headers.items()
            if not any(char in str(key) + str(value) for char in "\r\n")
        ]
        if safe_headers:
            ffmpeg_command.extend(["-headers", "\r\n".join(safe_headers) + "\r\n"])
        ffmpeg_command.extend(["-i", media_url])

        if media_format.get("vcodec") not in (None, "none"):
            output_maps.extend(["-map", f"{input_index}:v:0"])
            mapped_video = True
        if media_format.get("acodec") not in (None, "none"):
            output_maps.extend(["-map", f"{input_index}:a:0"])
            mapped_audio = True
        elif len(requested_formats) > 1 and input_index > 0:
            # Some Vimeo HLS audio manifests omit acodec in yt-dlp's JSON.
            # With bestvideo+bestaudio, later requested formats are audio tracks.
            output_maps.extend(["-map", f"{input_index}:a:0"])
            mapped_audio = True

    if not mapped_video:
        print("Không tìm thấy luồng video trong metadata Vimeo.", file=sys.stderr)
        return False, filename
    if not mapped_audio:
        print("Cảnh báo: metadata không có luồng âm thanh; sẽ chỉ tải hình.", file=sys.stderr)
    ffmpeg_command.extend(output_maps)
    ffmpeg_command.extend(["-c", "copy", "-f", "matroska", "pipe:1"])

    rclone_command = [
        "rclone",
        "rcat",
        f"{remote}:{filename}",
        "--drive-root-folder-id",
        folder_id,
    ]

    try:
        ffmpeg_process = subprocess.Popen(ffmpeg_command, stdout=subprocess.PIPE)
    except FileNotFoundError:
        print("Không tìm thấy ffmpeg. Trên Mac cài bằng: brew install ffmpeg", file=sys.stderr)
        return False, filename

    assert ffmpeg_process.stdout is not None
    try:
        rclone_process = subprocess.Popen(rclone_command, stdin=ffmpeg_process.stdout)
    except FileNotFoundError:
        ffmpeg_process.stdout.close()
        ffmpeg_process.terminate()
        ffmpeg_process.wait()
        print("Không tìm thấy rclone. Cài rclone và cấu hình remote Google Drive.", file=sys.stderr)
        return False, filename

    ffmpeg_process.stdout.close()
    rclone_status = rclone_process.wait()
    ffmpeg_status = ffmpeg_process.wait()
    return rclone_status == 0 and ffmpeg_status == 0, filename


def upload_urls_to_drive(
    video_urls: set[str],
    output_dir: Path,
    referer: str,
    remote: str,
    folder_id: str,
) -> int:
    archive_file = output_dir / "drive_uploaded.txt"
    uploaded_ids = set()
    if archive_file.exists():
        uploaded_ids = set(archive_file.read_text(encoding="utf-8").splitlines())

    failed = 0
    for video_url in sorted(video_urls):
        video_id_match = VIMEO_ID_RE.search(video_url)
        if not video_id_match:
            continue
        video_id = video_id_match.group(1)
        if video_id in uploaded_ids:
            print(f"Bỏ qua video đã tải lên: {video_id}")
            continue

        print(f"Đang ghép luồng và truyền video {video_id} lên Google Drive...")
        try:
            success, filename = upload_video_stream(
                video_url, referer, remote, folder_id
            )
        except OSError as exc:
            print(f"Không thể chạy lệnh tải/tải lên cho {video_id}: {exc}", file=sys.stderr)
            success, filename = False, ""

        if success:
            with archive_file.open("a", encoding="utf-8") as archive:
                archive.write(video_id + "\n")
            print(f"Đã tải lên Drive: {filename}")
        else:
            failed += 1
            print(f"Tải lên thất bại: {video_id}", file=sys.stderr)

    return 1 if failed else 0


def read_video_urls(url_file: Path) -> set[str]:
    video_urls: set[str] = set()
    for line in url_file.read_text(encoding="utf-8").splitlines():
        value = line.strip()
        match = VIMEO_ID_RE.search(value)
        if match:
            video_urls.add(f"https://player.vimeo.com/video/{match.group(1)}")
    return video_urls


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Crawl a dictionary listing or one /tu-ngu/ page, collect Vimeo embeds, "
            "and optionally download them with yt-dlp."
        )
    )
    parser.add_argument(
        "start_url",
        help="Listing URL to crawl, or one detail URL such as /tu-ngu/bang-58.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("downloads"),
        help="Folder for the URL list and downloaded videos (default: downloads).",
    )
    parser.add_argument(
        "--download",
        action="store_true",
        help="Download videos to the local output folder with yt-dlp.",
    )
    parser.add_argument(
        "--drive-folder-id",
        help="Stream videos directly to this Google Drive folder ID using rclone.",
    )
    parser.add_argument(
        "--reuse-url-file",
        type=Path,
        help="Read Vimeo URLs from this existing file and skip crawling the website.",
    )
    parser.add_argument(
        "--rclone-remote",
        default="gdrive",
        help="Configured rclone Google Drive remote name (default: gdrive).",
    )
    parser.add_argument(
        "--delay",
        type=float,
        default=0.4,
        help="Pause between page requests in seconds (default: 0.4).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="HTTP timeout in seconds (default: 30).",
    )
    parser.add_argument(
        "--max-listing-pages",
        type=int,
        default=100,
        help="Maximum number of pagination pages to follow (default: 100).",
    )
    args = parser.parse_args()

    if args.download and args.drive_folder_id:
        parser.error("Chọn --download hoặc --drive-folder-id, không dùng cả hai.")

    if args.reuse_url_file:
        try:
            video_urls = read_video_urls(args.reuse_url_file.expanduser())
        except OSError as exc:
            print(f"Không đọc được danh sách URL {args.reuse_url_file}: {exc}", file=sys.stderr)
            return 1
        listing_count = detail_count = 0
        print(f"Dùng danh sách Vimeo đã có: {args.reuse_url_file}", flush=True)
    else:
        try:
            video_urls, listing_count, detail_count = collect_video_urls(
                args.start_url,
                delay=max(args.delay, 0),
                timeout=args.timeout,
                max_listing_pages=max(args.max_listing_pages, 1),
            )
        except (ValueError, HTTPError, URLError, TimeoutError) as exc:
            print(f"Không crawl được: {exc}", file=sys.stderr)
            return 1

    args.output_dir.mkdir(parents=True, exist_ok=True)
    url_file = args.output_dir / "vimeo_urls.txt"
    url_file.write_text("\n".join(sorted(video_urls)) + ("\n" if video_urls else ""), encoding="utf-8")

    if args.reuse_url_file:
        print("Đã bỏ qua bước crawl website.")
    else:
        print(f"Trang danh sách đã đọc: {listing_count}")
        print(f"Trang từ đã đọc: {detail_count}")
    print(f"Video Vimeo tìm thấy: {len(video_urls)}")
    print(f"Danh sách URL: {url_file}")

    referer = f"{urlparse(args.start_url).scheme}://{urlparse(args.start_url).netloc}/"
    if args.drive_folder_id:
        if not video_urls:
            print("Không tìm thấy URL Vimeo nên không chạy tải lên.", file=sys.stderr)
            return 1
        return upload_urls_to_drive(
            video_urls,
            args.output_dir,
            referer,
            args.rclone_remote,
            args.drive_folder_id,
        )

    if not args.download:
        print("Chưa tải video. Thêm --download để lưu cục bộ hoặc --drive-folder-id để truyền thẳng lên Drive.")
        return 0
    if not video_urls:
        print("Không tìm thấy URL Vimeo nên không chạy yt-dlp.", file=sys.stderr)
        return 1

    command = [
        "yt-dlp",
        "--referer",
        referer,
        "--batch-file",
        str(url_file),
        "--download-archive",
        str(args.output_dir / "downloaded.txt"),
        "-o",
        str(args.output_dir / "%(title)s [%(id)s].%(ext)s"),
    ]
    try:
        return subprocess.run(command, check=False).returncode
    except FileNotFoundError:
        print("Không tìm thấy yt-dlp. Cài bằng: python3 -m pip install yt-dlp", file=sys.stderr)
        return 127


if __name__ == "__main__":
    raise SystemExit(main())
