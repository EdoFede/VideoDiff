# VideoDiff

A command-line tool to compare differences between two or more video files at a glance. It uses `ffprobe` to extract metadata and displays a side-by-side colored table highlighting what differs.

## Features

- **Container & general info** - file format, size, duration
- **Video** - codec, profile, resolution, frame rate, color space, bitrate
- **Audio tracks** - codec/profile, language, channels, sample rate, bitrate (sorted for cross-file alignment)
- **Subtitles** - codec, language, forced flag (sorted for cross-file alignment)
- **Chapters** - count, temporal alignment check with drift tolerance, chapter name comparison
- **Per-cell diff highlighting** - only cells that differ from the most common value are colored in yellow
- **Plain text export** - save the table to a file with `-o`

## Requirements

- Python 3.10+
- `ffprobe` (part of [FFmpeg](https://ffmpeg.org/))

## Usage

```
python3 videodiff.py file1.mkv file2.mkv [file3.mkv ...]
```

### Options

| Flag | Description |
|------|-------------|
| `-o FILE`, `--output FILE` | Export the comparison table to a plain text file |

### Examples

Compare two files:
```
python3 videodiff.py movie_v1.mkv movie_v2.mkv
```

Compare three files and export:
```
python3 videodiff.py movie_v1.mkv movie_v2.mkv movie_v3.mkv -o comparison.txt
```

## Example output

```
┌────────────────────┬────────────────────────────────────────────┬────────────────────────────────────────────┐
│                    │ File 1                                     │ File 2                                     │
│ Filename           │ Planes (2013) v1.mkv                       │ Planes (2013) v2.mkv                       │
├────────────────────┼────────────────────────────────────────────┼────────────────────────────────────────────┤
│ GENERAL INFO                                                                                                 │
├────────────────────┼────────────────────────────────────────────┼────────────────────────────────────────────┤
│ Container          │ MKV (matroska,webm)                        │ MKV (matroska,webm)                        │
│ File size          │ 21.16 GB                                   │ 21.61 GB                                   │
│ Duration           │ 01:31:35.296                               │ 01:31:35.296                               │
├────────────────────┼────────────────────────────────────────────┼────────────────────────────────────────────┤
│ VIDEO                                                                                                        │
├────────────────────┼────────────────────────────────────────────┼────────────────────────────────────────────┤
│ Codec              │ H264 (High)                                │ H264 (High)                                │
│ Resolution         │ 1920x1080                                  │ 1920x1080                                  │
│ Frame rate         │ 23.976 fps                                 │ 23.976 fps                                 │
│ Color space        │ yuv420p                                    │ yuv420p                                    │
│ Video bitrate      │ ~33.1 Mbps (overall)                       │ ~33.8 Mbps (overall)                       │
├────────────────────┼────────────────────────────────────────────┼────────────────────────────────────────────┤
│ AUDIO                                                                                                        │
├────────────────────┼────────────────────────────────────────────┼────────────────────────────────────────────┤
│ Audio tracks       │ 2                                          │ 4                                          │
│   Audio #1         │ ENG | DTS-HD MA | 7.1 | 48kHz              │ ENG | DTS-HD MA | 7.1 | 48kHz              │
│   Audio #2         │ FRE | DTS-HD HRA | 7.1 | 48kHz             │ ENG | AC3 | 5.1 | 48kHz | 640 kbps         │
│   Audio #3         │ ---                                        │ ITA | DTS | 5.1 | 48kHz | 1536 kbps        │
│   Audio #4         │ ---                                        │ ITA | AC3 | 5.1 | 48kHz | 640 kbps         │
├────────────────────┼────────────────────────────────────────────┼────────────────────────────────────────────┤
│ SUBTITLES                                                                                                    │
├────────────────────┼────────────────────────────────────────────┼────────────────────────────────────────────┤
│ Subtitle tracks    │ 3                                          │ 4                                          │
│   Sub #1           │ ENG | HDMV_PGS_SUBTITLE | (ENG FULL SDH)   │ ENG | SUBRIP | (Normale)                   │
│   Sub #2           │ ENG | HDMV_PGS_SUBTITLE | (ENG FULL)       │ ENG | SUBRIP | (Non Udenti)                │
│   Sub #3           │ FRE | HDMV_PGS_SUBTITLE | (FR FULL)        │ ITA | SUBRIP | FORCED | (Forced)           │
│   Sub #4           │ ---                                        │ ITA | SUBRIP | (Normale)                   │
├────────────────────┼────────────────────────────────────────────┼────────────────────────────────────────────┤
│ CHAPTERS                                                                                                     │
├────────────────────┼────────────────────────────────────────────┼────────────────────────────────────────────┤
│ Chapter count      │ 20                                         │ 20                                         │
│ Alignment          │ YES (max drift: 0.001s)                    │ YES (max drift: 0.001s)                    │
│ Chapter names      │ Different                                  │ Different                                  │
│   Naming scheme    │ "Chapitre 01" .. "Chapitre 20"             │ "00:00:00.000" .. "01:16:26.915"           │
└────────────────────┴────────────────────────────────────────────┴────────────────────────────────────────────┘
```

> In terminal output, differing cells are highlighted in yellow for quick visual scanning.

