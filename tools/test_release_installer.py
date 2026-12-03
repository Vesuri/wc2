#!/usr/bin/env python3
"""Run release/Install in real Installer 43 under FS-UAE with scripted answers.
From Secret Weapons of the Luftwaffe's tools/test_release_installer.py (docs/upstream.md).

    python3 tools/test_release_installer.py [mode ...] [--archive LHA] [--keep DIR]

The installation files are the package members (tools/package_release.py from the
current build), or with --archive those decoded from a release archive. --keep copies
the last mode's installed WC2 drawer to DIR.

Modes: fresh (images), files (the disks' files in one drawer), floppies (the PC0: loop:
each "insert disk" request is answered by assigning PC0: to that disk's files, as
Workbench 2.04 has no CrossDOS), keep (Use existing), replace (Replace over a damaged
install), remove, bad-disks (a corrupted image), no-exe (no WC2 beside the script:
asked for), wrong-exe (a 0.0 WC2 beside it: getversion refuses
it, asked for). WC2InstallData runs on the emulated 68030; installed game files must
equal the original installer's tree without the DOS programs; saved games must survive
Keep and Replace, and a refused source must leave the install as it was.
Inputs are local (as tools/install-data/test_install.py), Installer 43, WHDLoad,
Kickstart 3.1, the Workbench floppy. Each emulator is stopped by its own PID.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools/install-data'))
from test_install import DOS_ONLY, FILES, IMAGES, INSTALLED  # noqa: E402
from test_install import tree as host_tree  # noqa: E402
from package_release import PREFIX, members  # noqa: E402

AMIGA = Path.home() / '.local/share/amiga'
WORKBENCH = Path(os.environ.get('WORKBENCH_ADF', AMIGA / 'Workbenchv2.04rev37.67Workbench.adf'))
INSTALLER = Path(os.environ.get('INSTALLER43', AMIGA / 'Installer43/Installer'))
WHDLOAD = Path(os.environ.get('WHDLOAD', AMIGA / 'WHDLoad')) / 'C/WHDLoad'
KICK = Path(os.environ.get('KICKSTART_A1200', AMIGA / 'Kickstarts/kick40068.A1200'))
SCRIPT = os.environ.get('INSTALL_SCRIPT')  # sabotage override of the package's Install
PACKAGE = {}
MODES = ('fresh', 'files', 'floppies', 'keep', 'replace', 'remove', 'bad-disks', 'no-exe', 'wrong-exe')
EXISTING = ('keep', 'replace', 'remove', 'bad-disks')
EXE = {}  # the release executable the requests answer with
SAVE = b'saved game written by the game'
DISK_OF = {}  # disk file name -> disk number (INSTALL.DAT)


def tree(base):
    # FS-UAE keeps Amiga protection bits and dates in .uaem sidecar files.
    return {k: p for k, p in host_tree(base).items() if not k.lower().endswith('.uaem')}


def replace_form(text, start, replacement):
    a = text.index(start)
    depth, quoted, i = 0, False, a
    while i < len(text):
        c = text[i]
        if quoted and c == '\\':
            i += 2
            continue
        if c == '"':
            quoted = not quoted
        elif not quoted:
            if c == '(':
                depth += 1
            elif c == ')':
                depth -= 1
                if depth == 0:
                    return text[:a] + replacement + text[i + 1:]
        i += 1
    raise ValueError('unbalanced Installer form: ' + start)


def mark(name, then=''):
    return f'((textfile (dest "DH2:{name}") (append "yes")) {then})'


def script(mode):
    s = (Path(SCRIPT).read_bytes() if SCRIPT else PACKAGE['Install']).decode('latin-1')
    s = replace_form(s, '(welcome)', '(if 0 (welcome))')
    s = replace_form(s, '(set #source', '(set #source "DH0:")')
    s = s.replace('SYS:Utilities/MultiView', 'Execute DH0:multiview').replace('SYS:Utilities/More', 'Execute DH0:more')
    s = replace_form(s, '(set #exe\n', mark('exe-asked', '(set #exe "DH2:download/WC2")'))
    s = replace_form(s, '(set #parent', mark('parent-asked', '(set #parent "DH2:out")'))
    s = replace_form(s, '(set #remove-existing', mark('remove-asked', f'(set #remove-existing {int(mode == "remove")})'))
    s = replace_form(s, '(set #install-data\n', mark('reuse-asked', f'(set #install-data {int(mode in ("replace", "bad-disks"))})'))
    s = replace_form(s, '(set #from-floppies', mark('source-asked', f'(set #from-floppies {int(mode == "floppies")})'))
    disks = 'DH2:files' if mode == 'files' else 'DH2:disks'
    s = replace_form(s, '(set #disks\n', mark('disks-asked', f'(set #disks "{disks}")'))
    s = replace_form(s, '(message ("Insert Wing Commander II disk',
                     mark('floppy-asked', '(run ("Assign PC0: DH2:floppy%ld" #n))'))
    s = replace_form(s, '(abort "The Wing Commander II disks', mark('disks-refused', '(exit (quiet))'))
    s = replace_form(s, '(exit)', '(exit (quiet))')
    return s.encode('latin-1')


def fixture(mode, base):
    boot, out = base / 'boot', base / 'out'
    for p in (boot / 's', boot / 'env', boot / 'devs/Kickstarts', out, base / 'state'):
        p.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(INSTALLER, boot / 'Installer')
    shutil.copyfile(WHDLOAD, boot / 'WHDLoad')
    for name, data in PACKAGE.items():
        if name != 'WC2' or mode != 'no-exe':
            (boot / name).write_bytes(data)
    if mode == 'wrong-exe':
        version = (ROOT / 'VERSION').read_text().strip()
        marker = f'$VER: WC2 {version} ('.encode()
        assert EXE['WC2'].count(marker) == 1
        (boot / 'WC2').write_bytes(EXE['WC2'].replace(marker, b'$VER: WC2 0.0 ('))
    (base / 'download').mkdir()
    (base / 'download/WC2').write_bytes(EXE['WC2'])
    (boot / 'Install').write_bytes(script(mode))
    (boot / 'devs/Kickstarts/kick40068.A1200').touch()
    (boot / 'devs/Kickstarts/kick40068.A1200.RTB').touch()
    for viewer, rc in (('multiview', 20 if mode == 'fresh' else 0), ('more', 0)):
        (boot / viewer).write_text(f'.key FILE/A\nEcho "<FILE>" >DH2:{viewer}-readme\nQuit {rc}\n')
    (boot / 'env/WHDLInstPath').write_text('DH2:previous parent')
    (base / 'disks').mkdir()
    for n in range(1, 8):
        data = bytearray((IMAGES / f'disk{n}.img').read_bytes())
        if mode == 'bad-disks' and n == 4:
            data[900000] ^= 1
        (base / f'disks/Disk{n}.img').write_bytes(data)
    if mode == 'files':
        shutil.copytree(FILES, base / 'files')
    if mode == 'floppies':
        for name, n in DISK_OF.items():
            (base / f'floppy{n}').mkdir(exist_ok=True)
            shutil.copyfile(FILES / name, base / f'floppy{n}' / name)
    data = out / 'WC2/data'
    if mode in EXISTING:
        for name, path in REFERENCE_FILES.items():
            (data / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, data / name)
            (data / name).chmod(0o644)
        (data / 'GAMEDAT/SAVEGAME.WC2').write_bytes(SAVE)
        if mode in ('keep', 'replace'):
            (data / 'GAMEDAT/WC2LOGO.VGA').write_bytes(b'damaged')
        (out / 'WC2/old-marker').touch()
    (out / 'unrelated').write_text('keep')
    (boot / 's/startup-sequence').write_text(
        'CD DH0:\nStack 16384\nDF0:C/Assign C: DF0:C\nDF0:C/Assign LIBS: DF0:Libs\n'
        'DF0:C/Assign DEVS: DH0:devs\nDF0:C/Assign ENV: RAM:\nDF0:C/Assign ENVARC: DH0:env\n'
        'Copy ENVARC:WHDLInstPath ENV:WHDLInstPath\nDF0:C/Assign T: RAM:\nPath DH0: ADD\nC:LoadWB\n'
        'Installer SCRIPT DH0:Install APPNAME WC2 MINUSER NOVICE DEFUSER NOVICE '
        'LOGFILE DH2:installer.log NOPRETEND >DH2:console.log\nEcho done >DH2:finished\n')


def emulate(base, seconds):
    with (base / 'emulator.log').open('w') as log:
        emu = subprocess.Popen([os.environ.get('FSUAE', 'fs-uae'), '--amiga_model=A1200', '--cpu=68030',
            '--uae_cpu_model=68030', '--jit_compiler=0', '--chip_memory=2048', '--fast_memory=8192',
            '--kickstart_file=' + str(KICK), '--hard_drive_0=' + str(base / 'boot'), '--hard_drive_0_priority=10',
            '--hard_drive_2=' + str(base), '--floppy_drive_0=' + str(WORKBENCH), '--audio_driver=dummy',
            '--warp_mode=1', '--fullscreen=0', '--automatic_input_grab=0',
            '--base_dir=' + str(base / 'fsuae'), '--state_dir=' + str(base / 'state')],
            stdout=log, stderr=log, env=dict(os.environ, SDL_AUDIODRIVER='dummy'))
        try:
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline and not (base / 'finished').exists():
                if emu.poll() is not None:
                    raise SystemExit(f'FAIL: emulator exited ({base})')
                time.sleep(.25)
            time.sleep(1)
        finally:
            emu.terminate()
            try:
                emu.wait(timeout=5)
            except subprocess.TimeoutExpired:
                emu.kill()
                emu.wait()
    assert (base / 'finished').exists(), f'Installer did not finish: {base}'


def check(mode, base):
    asked = lambda name: (base / name).exists()
    dest = base / 'out/WC2'
    data = dest / 'data'
    assert (base / 'multiview-readme').read_text().strip() == 'DH0:ReadMe'
    assert asked('more-readme') == (mode == 'fresh')
    assert (base / 'boot/env/WHDLInstPath').read_text().strip() == 'DH2:out'
    assert (base / 'out/unrelated').read_text() == 'keep'
    assert not (dest / 'InstallStaging').exists(), 'staging drawer left behind'
    assert not (dest / 'InstallDisks').exists(), 'floppy copies left behind'
    existing = mode in EXISTING
    beside = 'WC2' in PACKAGE and mode not in ('no-exe', 'wrong-exe')
    assert asked('exe-asked') != beside, 'executable request'
    assert asked('remove-asked') == existing
    assert asked('reuse-asked') == (mode in ('keep', 'replace', 'bad-disks'))
    assert asked('source-asked') == (mode != 'keep')
    assert asked('floppy-asked') == (mode == 'floppies')
    if mode == 'bad-disks':
        assert asked('disks-refused')
        # Refused before anything was copied: the earlier install is unchanged.
        assert not (data / 'WC2').exists() and not (dest / 'WC2.slave').exists()
        files = {k: p for k, p in tree(data).items() if k != 'GAMEDAT/SAVEGAME.WC2'}
        assert files.keys() == REFERENCE_FILES.keys()
        assert (data / 'GAMEDAT/SAVEGAME.WC2').read_bytes() == SAVE
        return
    assert asked('disks-asked') == (mode not in ('keep', 'floppies'))
    files = tree(data)
    assert files.pop('WC2') and (data / 'WC2').read_bytes() == EXE['WC2']
    kept = mode in ('keep', 'replace')
    assert (files.pop('GAMEDAT/SAVEGAME.WC2', None) is not None) == kept, 'saved game'
    assert files.keys() == REFERENCE_FILES.keys(), sorted(files.keys() ^ REFERENCE_FILES.keys())[:8]
    for name, path in REFERENCE_FILES.items():
        expected = b'damaged' if mode == 'keep' and name == 'GAMEDAT/WC2LOGO.VGA' else path.read_bytes()
        assert files[name].read_bytes() == expected, name
    assert (dest / 'ReadMe').exists() and (dest / 'ReadMe.info').exists()
    assert (dest / 'old-marker').exists() == kept
    assert (dest / 'WC2.slave').read_bytes() == PACKAGE['WC2.slave']
    # WC2.info starts the program directly, WC2 (WHDLoad).info through the slave (X-Wing's);
    # both are the package's game icon (a project icon, do_Type 4) with a 16 KiB stack.
    direct, whdload = (dest / 'WC2.info').read_bytes(), (dest / 'WC2 (WHDLoad).info').read_bytes()
    for icon in (direct, whdload):
        assert icon[:4] == b'\xe3\x10\0\1' and icon[48] == 4 and icon[74:78] == (16384).to_bytes(4, 'big'), 'icon'
    assert b'data/WC2\0' in direct and b'WHDLoad' not in direct and b'lave' not in direct.lower(), 'direct icon'
    assert b'WHDLoad\0' in whdload
    whdload = whdload.lower()
    assert b'slave=wc2.slave\0' in whdload and b'preload\0' in whdload and b'custom1' not in whdload, 'tool types'


REFERENCE_FILES = {}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('modes', nargs='*', default=MODES)
    p.add_argument('--archive', type=Path)
    p.add_argument('--keep', type=Path)
    args = p.parse_args()
    assert set(args.modes) <= set(MODES), args.modes
    if args.archive:
        names = subprocess.run(['lha', 'lq', str(args.archive)], check=True, capture_output=True, text=True).stdout
        for line in names.splitlines():
            m = re.search(r' \d\d:\d\d (.+)$', line)  # lha lq: ... Nov 19 00:00 NAME
            name = m[1] if m else ''
            if name.startswith(PREFIX + '/'):
                PACKAGE[name[len(PREFIX) + 1:]] = subprocess.run(['lha', 'pq', str(args.archive), name],
                                                                 check=True, capture_output=True).stdout
        assert {'Install', 'WC2.slave', 'WC2InstallData'} <= PACKAGE.keys(), sorted(PACKAGE)
    else:
        PACKAGE.update(members(ROOT / 'amiga/out/Wc2-release.exe'))
    EXE['WC2'] = PACKAGE.get('WC2') or (ROOT / 'amiga/out/Wc2-release.exe').read_bytes()
    REFERENCE_FILES.update((k, p) for k, p in host_tree(INSTALLED).items() if k not in DOS_ONLY)
    table = (FILES / 'INSTALL.DAT').read_bytes()
    for i in range(0, len(table) - 19, 20):
        name = table[i:i + 13].split(b'\0')[0].decode()
        if name:
            DISK_OF[name] = table[i + 13]
    (ROOT / 'tmp').mkdir(exist_ok=True)
    for mode in args.modes:
        base = Path(tempfile.mkdtemp(prefix=f'installer-{mode}-', dir=ROOT / 'tmp'))
        print(base, flush=True)
        fixture(mode, base)
        emulate(base, 1800)
        check(mode, base)
        print(f'PASS: Installer {mode}', flush=True)
        if args.keep and mode == args.modes[-1]:
            shutil.rmtree(args.keep, ignore_errors=True)
            shutil.copytree(base / 'out/WC2', args.keep, ignore=shutil.ignore_patterns('*.uaem'))
            shutil.copyfile(base / 'out/WC2.info', args.keep.with_name(args.keep.name + '.info'))
            print('Installed drawer:', args.keep)
        shutil.rmtree(base)


if __name__ == '__main__':
    main()
