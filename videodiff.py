#!/usr/bin/env python3
"""VideoDiff - Compare differences between video files using ffprobe."""

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field


# ── ANSI colors ──────────────────────────────────────────────────────────────
class C:
    RESET   = "\033[0m"
    BOLD    = "\033[1m"
    DIM     = "\033[2m"
    RED     = "\033[91m"
    GREEN   = "\033[92m"
    YELLOW  = "\033[93m"
    BLUE    = "\033[94m"
    MAGENTA = "\033[95m"
    CYAN    = "\033[96m"
    WHITE   = "\033[97m"


# ── Data structures ─────────────────────────────────────────────────────────
@dataclass
class AudioTrack:
    codec: str
    profile: str
    language: str
    channels: int
    sample_rate: int
    bitrate: str
    title: str

    def sort_key(self) -> str:
        """Key for sorting: language, then codec profile, then channels desc."""
        codec_str = self.profile if self.profile and self.profile != "unknown" else self.codec
        return f"{self.language}|{codec_str}|{self.channels:02d}"

    def summary(self) -> str:
        ch_label = {1: "mono", 2: "stereo", 6: "5.1", 8: "7.1"}.get(self.channels, f"{self.channels}ch")
        codec_str = self.codec.upper()
        if self.profile and self.profile != "unknown":
            codec_str = self.profile
        sr = f"{self.sample_rate // 1000}kHz" if self.sample_rate else "?"
        br = self._fmt_bitrate()
        parts = [self.language.upper(), codec_str, ch_label, sr]
        if br:
            parts.append(br)
        return " | ".join(parts)

    def _fmt_bitrate(self) -> str:
        if not self.bitrate or self.bitrate == "N/A":
            return ""
        try:
            return f"{int(self.bitrate) // 1000} kbps"
        except ValueError:
            return self.bitrate


@dataclass
class SubtitleTrack:
    codec: str
    language: str
    forced: bool
    title: str

    def sort_key(self) -> str:
        """Key for sorting: language, then forced (forced first), then codec."""
        forced_flag = "0" if self.forced else "1"
        return f"{self.language}|{forced_flag}|{self.codec}"

    def summary(self) -> str:
        parts = [self.language.upper(), self.codec.upper()]
        if self.forced:
            parts.append("FORCED")
        if self.title and self.title not in ("?", ""):
            parts.append(f"({self.title})")
        return " | ".join(parts)


@dataclass
class Chapter:
    start: float
    end: float
    title: str


@dataclass
class VideoInfo:
    filename: str
    short_name: str
    container: str
    duration: float
    file_size: int
    overall_bitrate: str
    video_codec: str
    video_profile: str
    video_bitrate: str
    video_resolution: str
    video_fps: str
    video_pix_fmt: str
    audio_tracks: list = field(default_factory=list)
    subtitle_tracks: list = field(default_factory=list)
    chapters: list = field(default_factory=list)


# ── Probing ──────────────────────────────────────────────────────────────────
def probe_file(path: str) -> VideoInfo:
    cmd = [
        "ffprobe", "-v", "quiet", "-print_format", "json",
        "-show_format", "-show_streams", "-show_chapters", path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"{C.RED}Error: cannot analyze {path}{C.RESET}", file=sys.stderr)
        sys.exit(1)

    data = json.loads(result.stdout)
    fmt = data.get("format", {})
    streams = data.get("streams", [])

    # Container
    container = fmt.get("format_name", "?")
    ext = os.path.splitext(path)[1].lstrip(".").upper()

    # Video stream
    video_streams = [s for s in streams if s.get("codec_type") == "video"]
    vs = video_streams[0] if video_streams else {}
    video_codec = vs.get("codec_name", "?")
    video_profile = vs.get("profile", "")
    video_bitrate = vs.get("bit_rate", "")
    width = vs.get("width", "?")
    height = vs.get("height", "?")
    video_resolution = f"{width}x{height}"
    video_pix_fmt = vs.get("pix_fmt", "?")

    # Frame rate from r_frame_rate (e.g. "24000/1001")
    r_fps = vs.get("r_frame_rate", "0/1")
    try:
        num, den = r_fps.split("/")
        fps_val = int(num) / int(den) if int(den) != 0 else 0
        video_fps = f"{fps_val:.3f}" if fps_val % 1 else f"{int(fps_val)}"
    except (ValueError, ZeroDivisionError):
        video_fps = r_fps

    overall_br = fmt.get("bit_rate", "0")

    # Audio tracks (sorted by language + codec for cross-file alignment)
    audio_tracks = []
    for s in streams:
        if s.get("codec_type") != "audio":
            continue
        tags = s.get("tags", {})
        audio_tracks.append(AudioTrack(
            codec=s.get("codec_name", "?"),
            profile=s.get("profile", "unknown"),
            language=tags.get("language", "und"),
            channels=s.get("channels", 0),
            sample_rate=int(s.get("sample_rate", 0) or 0),
            bitrate=s.get("bit_rate", "N/A"),
            title=tags.get("title", ""),
        ))
    audio_tracks.sort(key=lambda t: t.sort_key())

    # Subtitle tracks (sorted by language + forced + codec)
    subtitle_tracks = []
    for s in streams:
        if s.get("codec_type") != "subtitle":
            continue
        tags = s.get("tags", {})
        disp = s.get("disposition", {})
        forced = bool(disp.get("forced", 0))
        title = tags.get("title", "")
        if not forced and "forced" in title.lower():
            forced = True
        subtitle_tracks.append(SubtitleTrack(
            codec=s.get("codec_name", "?"),
            language=tags.get("language", "und"),
            forced=forced,
            title=title,
        ))
    subtitle_tracks.sort(key=lambda t: t.sort_key())

    # Chapters
    chapters = []
    for ch in data.get("chapters", []):
        chapters.append(Chapter(
            start=float(ch.get("start_time", 0)),
            end=float(ch.get("end_time", 0)),
            title=ch.get("tags", {}).get("title", ""),
        ))

    return VideoInfo(
        filename=path,
        short_name=os.path.basename(path),
        container=f"{ext} ({container})",
        duration=float(fmt.get("duration", 0)),
        file_size=int(fmt.get("size", 0)),
        overall_bitrate=overall_br,
        video_codec=video_codec,
        video_profile=video_profile,
        video_bitrate=video_bitrate if video_bitrate else overall_br,
        video_resolution=video_resolution,
        video_fps=video_fps,
        video_pix_fmt=video_pix_fmt,
        audio_tracks=audio_tracks,
        subtitle_tracks=subtitle_tracks,
        chapters=chapters,
    )


# ── Formatting helpers ───────────────────────────────────────────────────────
def fmt_duration(secs: float) -> str:
    h = int(secs // 3600)
    m = int((secs % 3600) // 60)
    s = secs % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}"


def fmt_bitrate(br: str) -> str:
    try:
        val = int(br)
        if val >= 1_000_000:
            return f"{val / 1_000_000:.1f} Mbps"
        return f"{val // 1000} kbps"
    except (ValueError, TypeError):
        return str(br)


def fmt_size(size: int) -> str:
    if size >= 1_000_000_000:
        return f"{size / 1_073_741_824:.2f} GB"
    return f"{size / 1_048_576:.1f} MB"


def strip_ansi(s: str) -> str:
    return re.sub(r'\033\[[0-9;]*m', '', s)


def truncate_visible(s: str, maxlen: int) -> str:
    """Truncate to maxlen visible characters, preserving ANSI codes."""
    visible = 0
    i = 0
    while i < len(s) and visible < maxlen:
        m = re.match(r'\033\[[0-9;]*m', s[i:])
        if m:
            i += m.end()
        else:
            visible += 1
            i += 1
    if visible >= maxlen and i < len(s):
        rest = re.sub(r'\033\[[0-9;]*m', '', s[i:])
        if rest:
            return s[:i - 1] + "…" + C.RESET
    return s


# ── Table renderer ───────────────────────────────────────────────────────────
class TableRenderer:
    """Builds table rows and can output them to terminal (colored) or plain text file."""

    def __init__(self, label_w: int, col_w: int, n_cols: int):
        self.label_w = label_w
        self.col_w = col_w
        self.n = n_cols
        self.rows: list[tuple[str, ...]] = []  # (type, ...) tuples

    def _hline(self, ch="─", join="┼", left="├", right="┤") -> str:
        parts = [left + ch * (self.label_w + 2)]
        for _ in range(self.n):
            parts.append(ch * (self.col_w + 2))
        return join.join(parts) + right

    def top_line(self) -> str:
        return self._hline("─", "┬", "┌", "┐")

    def bot_line(self) -> str:
        return self._hline("─", "┴", "└", "┘")

    def add_header_row(self, names: list[str]):
        """Add the file number + file name header rows."""
        self.rows.append(("top",))
        file_labels = [f"File {i + 1}" for i in range(self.n)]
        self.rows.append(("hdr_tag", file_labels))
        self.rows.append(("hdr_name", names))

    def add_section(self, title: str):
        self.rows.append(("section", title))

    def add_row(self, label: str, values: list[str], highlight_diff: bool = True):
        self.rows.append(("row", label, values, highlight_diff))

    def add_bottom(self):
        self.rows.append(("bottom",))

    # ── Colored terminal output ──
    def print_colored(self):
        for entry in self.rows:
            kind = entry[0]
            if kind == "top":
                print(self.top_line())
            elif kind == "bottom":
                print(self.bot_line())
            elif kind == "hdr_tag":
                labels = entry[1]
                lbl = f" {'':<{self.label_w}}"
                cells = []
                for tag in labels:
                    cells.append(f" {C.BOLD}{tag}{C.RESET}{' ' * (self.col_w - len(tag))}")
                print(f"│{lbl} │" + " │".join(cells) + " │")
            elif kind == "hdr_name":
                names = entry[1]
                lbl = f" {C.CYAN}{'Filename':<{self.label_w}}{C.RESET}"
                cells = []
                for name in names:
                    display = name[:self.col_w]
                    cells.append(f" {C.WHITE}{display:<{self.col_w}}{C.RESET}")
                print(f"│{lbl} │" + " │".join(cells) + " │")
            elif kind == "section":
                title = entry[1]
                print(self._hline())
                inner_w = self.label_w + 2 + self.n * (self.col_w + 3) - 1
                print(f"│{C.BOLD}{C.MAGENTA} {title:<{inner_w}}{C.RESET}│")
                print(self._hline())
            elif kind == "row":
                _, label, values, highlight_diff = entry
                plain_values = [strip_ansi(v) for v in values]
                all_same = len(set(plain_values)) <= 1

                # Find the most common value to highlight only outliers
                if highlight_diff and not all_same:
                    from collections import Counter
                    counts = Counter(plain_values)
                    most_common_val = counts.most_common(1)[0][0]
                else:
                    most_common_val = None

                lbl = f" {C.CYAN}{label:<{self.label_w}}{C.RESET}"
                cells = []
                for v, pv in zip(values, plain_values):
                    v_trunc = truncate_visible(v, self.col_w)
                    v_plain = strip_ansi(v_trunc)
                    pad = self.col_w - len(v_plain)
                    is_diff = most_common_val is not None and pv != most_common_val
                    if is_diff:
                        cell = f" {C.YELLOW}{v_trunc}{C.RESET}{' ' * max(0, pad)}"
                    else:
                        cell = f" {v_trunc}{C.RESET}{' ' * max(0, pad)}"
                    cells.append(cell)
                print(f"│{lbl} │" + " │".join(cells) + " │")

    # ── Plain text export ──
    def export_text(self, filepath: str):
        lines = []
        for entry in self.rows:
            kind = entry[0]
            if kind == "top":
                lines.append(self._plain_hline("─", "┬", "┌", "┐"))
            elif kind == "bottom":
                lines.append(self._plain_hline("─", "┴", "└", "┘"))
            elif kind == "hdr_tag":
                labels = entry[1]
                lbl = f" {'':<{self.label_w}} "
                cells = [f" {tag:<{self.col_w}} " for tag in labels]
                lines.append("│" + lbl + "│" + "│".join(cells) + "│")
            elif kind == "hdr_name":
                names = entry[1]
                lbl = f" {'Filename':<{self.label_w}} "
                cells = [f" {name[:self.col_w]:<{self.col_w}} " for name in names]
                lines.append("│" + lbl + "│" + "│".join(cells) + "│")
            elif kind == "section":
                title = entry[1]
                lines.append(self._plain_hline("─", "┼", "├", "┤"))
                inner_w = self.label_w + 2 + self.n * (self.col_w + 3) - 1
                lines.append(f"│ {title:<{inner_w}}│")
                lines.append(self._plain_hline("─", "┼", "├", "┤"))
            elif kind == "row":
                _, label, values, _ = entry
                lbl = f" {label:<{self.label_w}} "
                cells = []
                for v in values:
                    plain = strip_ansi(v)
                    if len(plain) > self.col_w:
                        plain = plain[:self.col_w - 1] + "…"
                    cells.append(f" {plain:<{self.col_w}} ")
                lines.append("│" + lbl + "│" + "│".join(cells) + "│")

        with open(filepath, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    def _plain_hline(self, ch="─", join="┼", left="├", right="┤") -> str:
        parts = [left + ch * (self.label_w + 2)]
        for _ in range(self.n):
            parts.append(ch * (self.col_w + 2))
        return join.join(parts) + right


# ── Build comparison table ───────────────────────────────────────────────────
def build_table(infos: list[VideoInfo]) -> TableRenderer:
    n = len(infos)

    label_w = 18
    names = []
    for info in infos:
        name = info.short_name
        if len(name) > 50:
            name = name[:47] + "..."
        names.append(name)

    col_w = max(max(len(nm) for nm in names) + 2, 42)
    tbl = TableRenderer(label_w, col_w, n)

    # Header
    tbl.add_header_row(names)

    # ── General info ──
    tbl.add_section("GENERAL INFO")
    tbl.add_row("Container", [i.container for i in infos])
    tbl.add_row("File size", [fmt_size(i.file_size) for i in infos])
    tbl.add_row("Duration", [fmt_duration(i.duration) for i in infos])

    # ── Video ──
    tbl.add_section("VIDEO")
    tbl.add_row("Codec", [
        f"{i.video_codec.upper()} ({i.video_profile})" if i.video_profile else i.video_codec.upper()
        for i in infos
    ])
    tbl.add_row("Resolution", [i.video_resolution for i in infos])
    tbl.add_row("Frame rate", [f"{i.video_fps} fps" for i in infos])
    tbl.add_row("Color space", [i.video_pix_fmt for i in infos])

    vid_br = []
    for i in infos:
        if i.video_bitrate and i.video_bitrate != i.overall_bitrate:
            vid_br.append(fmt_bitrate(i.video_bitrate))
        else:
            vid_br.append(f"~{fmt_bitrate(i.overall_bitrate)} (overall)")
    tbl.add_row("Video bitrate", vid_br)

    # ── Audio (sorted tracks) ──
    tbl.add_section("AUDIO")
    max_audio = max(len(i.audio_tracks) for i in infos)
    tbl.add_row("Audio tracks", [str(len(i.audio_tracks)) for i in infos])

    for t in range(max_audio):
        values = []
        for i in infos:
            if t < len(i.audio_tracks):
                values.append(i.audio_tracks[t].summary())
            else:
                values.append(f"{C.DIM}---{C.RESET}")
        tbl.add_row(f"  Audio #{t + 1}", values)

    # ── Subtitles (sorted tracks) ──
    tbl.add_section("SUBTITLES")
    max_subs = max(len(i.subtitle_tracks) for i in infos)
    tbl.add_row("Subtitle tracks", [str(len(i.subtitle_tracks)) for i in infos])

    for t in range(max_subs):
        values = []
        for i in infos:
            if t < len(i.subtitle_tracks):
                values.append(i.subtitle_tracks[t].summary())
            else:
                values.append(f"{C.DIM}---{C.RESET}")
        tbl.add_row(f"  Sub #{t + 1}", values)

    # ── Chapters ──
    tbl.add_section("CHAPTERS")
    tbl.add_row("Chapter count", [str(len(i.chapters)) for i in infos])

    if all(len(i.chapters) > 0 for i in infos):
        chapter_counts = [len(i.chapters) for i in infos]
        same_count = len(set(chapter_counts)) == 1

        if same_count:
            # Check temporal alignment (0.1s tolerance)
            aligned = True
            max_drift = 0.0
            for ci in range(chapter_counts[0]):
                starts = [i.chapters[ci].start for i in infos]
                drift = max(starts) - min(starts)
                max_drift = max(max_drift, drift)
                if drift > 0.1:
                    aligned = False

            if aligned:
                align_str = f"{C.GREEN}YES{C.RESET} (max drift: {max_drift:.3f}s)"
            else:
                align_str = f"{C.YELLOW}PARTIAL{C.RESET} (max drift: {max_drift:.3f}s)"
            tbl.add_row("Alignment", [align_str] * n, highlight_diff=False)

            # Compare chapter names
            name_diffs = []
            for ci in range(chapter_counts[0]):
                titles = [i.chapters[ci].title for i in infos]
                if len(set(titles)) > 1:
                    name_diffs.append((ci + 1, titles))

            if name_diffs:
                tbl.add_row("Chapter names", [f"{C.YELLOW}Different{C.RESET}"] * n, highlight_diff=False)
                naming_patterns = []
                for i in infos:
                    titles = [ch.title for ch in i.chapters]
                    if titles:
                        naming_patterns.append(f'"{titles[0]}" .. "{titles[-1]}"')
                    else:
                        naming_patterns.append("?")
                tbl.add_row("  Naming scheme", naming_patterns)
            else:
                tbl.add_row("Chapter names", [f"{C.GREEN}Identical{C.RESET}"] * n, highlight_diff=False)
        else:
            tbl.add_row("Alignment", [f"{C.RED}N/A (different count){C.RESET}"] * n, highlight_diff=False)
    else:
        missing = []
        for i in infos:
            if len(i.chapters) == 0:
                missing.append(f"{C.DIM}No chapters{C.RESET}")
            else:
                missing.append(f"{len(i.chapters)} chapters")
        tbl.add_row("Alignment", missing, highlight_diff=False)

    tbl.add_bottom()
    return tbl


# ── Main ─────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(
        description="Compare differences between video files using ffprobe.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("files", nargs="+", help="Video files to compare (minimum 2)")
    parser.add_argument("-o", "--output", metavar="FILE",
                        help="Export comparison table to a plain text file")
    args = parser.parse_args()

    if len(args.files) < 2:
        parser.error("Specify at least 2 video files to compare.")

    # Check ffprobe availability
    try:
        subprocess.run(["ffprobe", "-version"], capture_output=True, check=True)
    except FileNotFoundError:
        print(f"{C.RED}Error: ffprobe not found. Install ffmpeg.{C.RESET}", file=sys.stderr)
        sys.exit(1)

    # Check that files exist
    for f in args.files:
        if not os.path.isfile(f):
            print(f"{C.RED}Error: file not found: {f}{C.RESET}", file=sys.stderr)
            sys.exit(1)

    infos = [probe_file(f) for f in args.files]

    print()
    print(f"  {C.BOLD}{C.GREEN}VideoDiff - Video file comparison{C.RESET}")
    print()

    tbl = build_table(infos)
    tbl.print_colored()

    if args.output:
        tbl.export_text(args.output)
        print(f"  {C.GREEN}Table exported to: {args.output}{C.RESET}")
        print()


if __name__ == "__main__":
    main()
