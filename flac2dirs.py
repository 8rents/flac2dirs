#!/usr/bin/env python3
"""
flac2dir: Sort and rename FLAC files and associated assets based on metatags.
Based on specifications in flac2dirs.md[span_1](start_span)[span_1](end_span).
"""

import os
import sys
import argparse
import pathlib
import shutil
import re

try:
    import yaml
except ImportError:
    sys.exit("Error: PyYAML is required. Install it via 'pip install PyYAML'.")

try:
    import mutagen.flac
except ImportError:
    sys.exit("Error: mutagen is required. Install it via 'pip install mutagen'.")

__version__ = "1.1.0"
__release_date__ = "2026-10-19"


def sanitize_filename(name, unsafe=False):
    """Sanitizes strings for safe filesystem usage unless unsafe flag is true[span_2](start_span)[span_2](end_span)."""
    if unsafe:
        return name
    # Replace invalid filename characters with an underscore
    cleaned = re.sub(r'[/\\:*\?"<>|]', '_', name)
    return cleaned.strip()


def title_case_string(text):
    """Converts song titles to title case[span_3](start_span)[span_3](end_span)."""
    return " ".join(word.capitalize() for word in text.split())


def load_config(args):
    """Loads configuration following the defined precedence order[span_4](start_span)[span_4](end_span)."""
    config = {
        "input": None,
        "output": None,
        "copy": True,
        "safenames": True,
        "padzeros": True,
        "numbertotals": False
    }

    # Potential YAML configuration file locations in order of precedence[span_5](start_span)[span_5](end_span)
    xdg_config = os.environ.get("XDG_CONFIG_HOME", pathlib.Path.home() / ".config")
    yaml_paths = [
        pathlib.Path("flac2dirs.yml"),
        pathlib.Path(xdg_config) / "flac2dirs" / "config.yml",
        pathlib.Path.home() / ".flac2dirs.yml"
    ]

    loaded_yaml = {}
    for yp in yaml_paths:
        if yp.is_file():
            try:
                with open(yp, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f)
                    if isinstance(data, dict):
                        if "flac2dirs" in data and isinstance(data["flac2dirs"], dict):
                            loaded_yaml = data["flac2dirs"]
                        else:
                            loaded_yaml = data
                break
            except Exception as e:
                print(f"Warning: Failed to parse config file {yp}: {e}", file=sys.stderr)

    # Apply YAML options
    for key in config:
        if key in loaded_yaml:
            config[key] = loaded_yaml[key]

    # Apply environment variables if paths not yet set[span_6](start_span)[span_6](end_span)
    if not config["input"] and os.environ.get("FLAC2DIRS_INPUT"):
        config["input"] = os.environ.get("FLAC2DIRS_INPUT")
    if not config["output"] and os.environ.get("FLAC2DIRS_OUTPUT"):
        config["output"] = os.environ.get("FLAC2DIRS_OUTPUT")

    # Command line arguments override everything
    if args.input_path:
        config["input"] = args.input_path
    if args.output_path:
        config["output"] = args.output_path

    if args.move:
        config["copy"] = False
    if args.copy:
        config["copy"] = True
    if args.unsafe_names:
        config["safenames"] = False

    return config


def parse_tag_value(value_list, default=1):
    """Parses tag values that might be formatted as 'track/total'."""
    if not value_list:
        return default, None
    val_str = str(value_list[0])
    if "/" in val_str:
        parts = val_str.split("/")
        try:
            return int(parts[0]), int(parts[1])
        except ValueError:
            return default, None
    try:
        return int(val_str), None
    except ValueError:
        return default, None


def main():
    parser = argparse.ArgumentParser(
        description="Sort and rename FLAC files and accompanying files based on metatags.",
        add_help=False
    )
    parser.add_argument("input_path", nargs="?", help="Input directory path")
    parser.add_argument("output_path", nargs="?", help="Output directory path")
    parser.add_argument("-m", "--move", action="store_true", help="Move files instead of copying")
    parser.add_argument("-c", "--copy", action="store_true", help="Copy files (default)")
    parser.add_argument("-u", "--unsafe-names", action="store_true", help="Disable safe filename sanitization")
    parser.add_argument("-h", "--help", action="store_true", help="Show help page")
    parser.add_argument("-v", "--version", action="store_true", help="Show version number")

    args = parser.parse_args()

    if args.version:
        print(f"flac2dir v{__version__} ({__release_date__})")
        sys.exit(0)

    if args.help:
        print("Usage: flac2dir [OPTIONS]... [-cs] [input-path] [output-path]")
        print("\nOptions:")
        print("  -m, --move              Move files instead of copying")
        print("  -c, --copy              Copy files (default)")
        print("  -u, --unsafe-names      Disable safe filename sanitization")
        print("  -h, --help              Show this help page")
        print("  -v, --version           Show version information")
        sys.exit(0)

    config = load_config(args)

    # Determine input and output directories
    if config["input"]:
        input_dir = pathlib.Path(config["input"]).resolve()
    else:
        input_dir = pathlib.Path.cwd()

    if config["output"]:
        output_dir = pathlib.Path(config["output"]).resolve()
    else:
        output_dir = pathlib.Path.cwd() / "flac2dirs"

    if not input_dir.exists():
        sys.exit(f"Error: Input path '{input_dir}' does not exist.")

    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"Scanning FLAC files in: {input_dir}")
    print(f"Output destination: {output_dir}")

    # Gather all FLAC files recursively, ignoring the output directory if nested
    flac_files = []
    for root, dirs, files in os.walk(input_dir):
        root_path = pathlib.Path(root)
        if output_dir in root_path.parents or root_path == output_dir:
            continue
        for file in files:
            if file.lower().endswith(".flac"):
                flac_files.append(root_path / file)

    if not flac_files:
        print("No FLAC files found.")
        sys.exit(0)

    # First pass: collect metadata and map source folders to albums
    album_tracks_map = {}
    file_metadata = []
    dir_to_albums = {}

    for fpath in flac_files:
        try:
            audio = mutagen.flac.FLAC(fpath)
        except Exception as e:
            print(f"Warning: Could not read tags from {fpath}: {e}", file=sys.stderr)
            continue

        tags = audio.tags or {}
        albumartist = tags.get("albumartist", tags.get("artist", ["Unknown Artist"])[0])
        if isinstance(albumartist, list):
            albumartist = albumartist[0]

        album = tags.get("album", ["Unknown Album"])[0]
        if isinstance(album, list):
            album = album[0]

        title = tags.get("title", [fpath.stem])[0]
        if isinstance(title, list):
            title = title[0]

        track_num, track_tot = parse_tag_value(tags.get("tracknumber"))
        disc_num, disc_tot = parse_tag_value(tags.get("discnumber"))

        clean_artist = str(albumartist).strip()
        clean_album = str(album).strip()
        album_key = (clean_artist, clean_album)

        file_metadata.append({
            "path": fpath,
            "albumartist": clean_artist,
            "album": clean_album,
            "title": str(title).strip(),
            "tracknumber": track_num,
            "tracktotal": track_tot,
            "discnumber": disc_num,
            "disctotal": disc_tot
        })

        album_tracks_map.setdefault(album_key, []).append(track_num)
        dir_to_albums.setdefault(fpath.parent, set()).add(album_key)

    # Calculate max totals per album if totals are missing from tags
    album_max_tracks = {ak: max(tracks) if tracks else 1 for ak, tracks in album_tracks_map.items()}

    # Determine max disctotals per album
    album_max_discs = {}
    for item in file_metadata:
        ak = (item["albumartist"], item["album"])
        d = item["discnumber"]
        current_max = album_max_discs.get(ak, 1)
        if d > current_max:
            album_max_discs[ak] = d

    # Copy/Move non-FLAC files found in source folders to their respective album directories
    copied_non_flac = set()
    for src_dir, albums in dir_to_albums.items():
        try:
            for item in src_dir.iterdir():
                if item.is_file() and not item.name.lower().endswith(".flac"):
                    if item in copied_non_flac:
                        continue
                    safe_asset_name = sanitize_filename(item.name, unsafe=not config["safenames"])
                    for albumartist, album in albums:
                        safe_artist = sanitize_filename(albumartist, unsafe=not config["safenames"])
                        safe_album = sanitize_filename(album, unsafe=not config["safenames"])
                        target_dir = output_dir / safe_artist / safe_album
                        target_dir.mkdir(parents=True, exist_ok=True)
                        target_asset_path = target_dir / safe_asset_name

                        if config["copy"]:
                            shutil.copy2(item, target_asset_path)
                            print(f"Copied asset: {item.name} -> {target_asset_path}")
                        else:
                            shutil.move(item, target_asset_path)
                            print(f"Moved asset: {item.name} -> {target_asset_path}")
                    copied_non_flac.add(item)
        except Exception as e:
            print(f"Warning: Error processing non-FLAC files in {src_dir}: {e}", file=sys.stderr)

    # Second pass: Process and copy/move FLAC files
    for meta in file_metadata:
        ak = (meta["albumartist"], meta["album"])
        tracktot = meta["tracktotal"] or album_max_tracks.get(ak, 1)
        disctot = meta["disctotal"] or album_max_discs.get(ak, 1)

        padzeros = config["padzeros"]
        if padzeros:
            track_pad = 3 if tracktot >= 100 else 2
            track_str = str(meta["tracknumber"]).zfill(track_pad)
            disc_str = str(meta["discnumber"]).zfill(2) if disctot > 1 else str(meta["discnumber"])
        else:
            track_str = str(meta["tracknumber"])
            disc_str = str(meta["discnumber"])

        song_title = title_case_string(meta["title"])
        include_disc = disctot > 1 or meta["discnumber"] > 1

        if config["numbertotals"]:
            if include_disc:
                filename = f"{disc_str}-{disctot} {track_str}-{tracktot} - {song_title}.flac"
            else:
                filename = f"{track_str}-{tracktot} - {song_title}.flac"
        else:
            if include_disc:
                filename = f"{disc_str}-{track_str} - {song_title}.flac"
            else:
                filename = f"{track_str} - {song_title}.flac"

        safe_artist = sanitize_filename(meta["albumartist"], unsafe=not config["safenames"])
        safe_album = sanitize_filename(meta["album"], unsafe=not config["safenames"])
        safe_filename = sanitize_filename(filename, unsafe=not config["safenames"])

        target_dir = output_dir / safe_artist / safe_album
        target_dir.mkdir(parents=True, exist_ok=True)
        target_file = target_dir / safe_filename

        if config["copy"]:
            shutil.copy2(meta["path"], target_file)
            print(f"Copied FLAC: {meta['path'].name} -> {target_file}")
        else:
            shutil.move(meta["path"], target_file)
            print(f"Moved FLAC: {meta['path'].name} -> {target_file}")

    print("\nSorting completed successfully!")


if __name__ == "__main__":
    main()
