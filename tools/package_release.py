#!/usr/bin/env python3
"""Create the minimal deterministic Amiga LHA distributions (LH5).
From Secret Weapons of the Luftwaffe's tools/package_release.py (docs/upstream.md).

    python3 tools/package_release.py amiga/out/Wc2-release.exe dist

  dist/WC2-<version>.lha          the release (GitHub), with the WC2 executable

No whdload.de archive without WC2 and no loose WC2 (owner, 2026-12-02: SWOTL's, not needed).

Members are refused when their SHA-256 is an original's: every hash in
reference/archives.sha256, disk-images.sha256, disk-files.sha256 and install.sha256.
"""
import argparse
from pathlib import Path
import _amigaxdev  # noqa: F401
from amigaxdev import release
from amigaxdev.release import crc16  # noqa: F401  (check_release.py imports it from here)

ROOT = Path(__file__).resolve().parent.parent
ORIGINAL_HASHES = {line.split()[0] for name in ('archives', 'disk-images', 'disk-files', 'install')
                   for line in (ROOT / f'reference/{name}.sha256').read_text().splitlines() if line.strip()}
PREFIX = 'WC2 Install'
STAMP = release.dos_stamp(2026, 12, 2)
ICONS = ROOT / 'release/icons'


def archive_names(version):
    """(archive name, omitted members): the one archive, with every member."""
    return ((f'WC2-{version}.lha', ()),)


def installer_icon(game=False):
    # WC2.inf is distributed as is; Installer copies it to both game icons and configures them, as
    # as RoF.inf in the reference package. No synthetic replacement artwork.
    return release.installer_icon(ICONS, 'Wing Commander II', game=game)


def members(executable):
    return {
        'WC2': executable.read_bytes(),
        'WC2.slave': (ROOT / 'build/whdload/Wc2.slave').read_bytes(),
        'WC2.inf': installer_icon(game=True),
        'WC2InstallData': (ROOT / 'build/install-data/WC2InstallData.exe').read_bytes(),
        'Install': (ROOT / 'release/Install').read_bytes(),
        'Install.info': installer_icon(),
        'ReadMe': (ROOT / 'release/ReadMe').read_bytes(),
        'ReadMe.info': release.template_icon(ICONS, 'readme.info.b64'),
        'LICENSE.LGPL.txt': (ROOT / 'tools/install-data/COPYING.LIB').read_bytes(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('executable', type=Path)
    parser.add_argument('output_directory', type=Path)
    args = parser.parse_args()
    version = (ROOT / 'VERSION').read_text().strip()
    files = members(args.executable)
    release.refuse_originals(files, ORIGINAL_HASHES)
    for name, omitted in archive_names(version):
        contents = {k: v for k, v in files.items() if k not in omitted}
        archive = release.write(args.output_directory / name,
                                release.archive(PREFIX, contents, release.template_icon(ICONS, 'drawer.info.b64'), STAMP))
        print(f'{archive}: {len(contents)} drawer contents plus drawer icon, {archive.stat().st_size} bytes')


if __name__ == '__main__':
    main()
