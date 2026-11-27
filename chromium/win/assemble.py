#!/usr/bin/env python3
"""Arrange a Visual Studio download (made by msvc-wine's vsdownload.py) the
way Chromium's packaged Windows toolchain is arranged, and describe it in
build/win_toolchain.json. Mirrors depot_tools/win_toolchain/
package_from_installed.py, which only runs on Windows.

usage: assemble.py <download dir> <debuggers dir> <target dir> <chromium src>
"""
import collections
import glob
import json
import os
import shutil
import sys

src, dbg, dst, chromium_src = sys.argv[1:5]
vc_ver = sorted(os.listdir(os.path.join(src, 'VC/Tools/MSVC')))[-1]
sdk_ver = '10.0.28000.0'
vc_tools = 'VC/Tools/MSVC/' + vc_ver
kits = 'Windows Kits/10'


def find(root, rel):
    """Resolve rel under root whatever the case of each part."""
    path = root
    for part in rel.split('/'):
        names = {n.lower(): n for n in os.listdir(path)}
        if part.lower() not in names:
            sys.exit('missing %s in %s' % (part, path))
        path = os.path.join(path, names[part.lower()])
    return path


def copy(rel, skip=()):
    def ignore(_, names):
        return [n for n in names if n.lower() in skip]
    shutil.copytree(find(src, rel), os.path.join(dst, rel), ignore=ignore,
                    dirs_exist_ok=True)


# Headers and libraries. clang-cl and lld-link do the compiling; cl.exe and
# its neighbours are copied because Chromium checks that they are present.
for part in ('include', 'lib', 'atlmfc', 'crt'):
    copy(vc_tools + '/' + part, skip=('arm', 'arm64', 'arm64ec', 'onecore'))
for cpu in ('x64', 'x86'):
    copy(vc_tools + '/bin/HostX64/' + cpu)
for part in ('Include/' + sdk_ver, 'Lib/' + sdk_ver, 'Redist', 'UnionMetadata',
             'References', 'bin/' + sdk_ver + '/x64',
             'bin/' + sdk_ver + '/x86'):
    copy(kits + '/' + part, skip=('arm', 'arm64'))
copy('DIA SDK')

# dbghelp, dbgcore and symsrv, which the build copies next to the binaries.
# The SDK that comes with Visual Studio leaves them out.
for nuget_cpu, cpu in (('amd64', 'x64'), ('x86', 'x86')):
    out = os.path.join(dst, kits, 'Debuggers', cpu)
    os.makedirs(out, exist_ok=True)
    for package, names in (('dbgeng', ('dbghelp.dll', 'dbgcore.dll')),
                           ('symsrv', ('symsrv.dll',))):
        for name in names:
            shutil.copy2(os.path.join(dbg, package, 'content', nuget_cpu, name),
                         out)

# Runtime DLLs, as package_from_installed.py lays them out.
redist = 'VC/Redist/MSVC'
for cpu, sysdir in (('x64', 'sys64'), ('x86', 'sys32')):
    os.makedirs(os.path.join(dst, sysdir), exist_ok=True)
    patterns = [
        os.path.join(src, redist, '*', cpu, 'Microsoft.VC*.CRT', '*'),
        os.path.join(src, redist, '*', 'debug_nonredist', cpu,
                     'Microsoft.VC*.DebugCRT', '*'),
        os.path.join(src, kits, 'Redist', sdk_ver, 'ucrt/DLLs', cpu, '*'),
        os.path.join(src, kits, 'bin', sdk_ver, cpu, 'ucrt/ucrtbased.dll'),
    ]
    count = 0
    for pattern in patterns:
        for f in glob.glob(pattern):
            shutil.copy2(f, os.path.join(dst, sysdir))
            count += 1
    if not count:
        sys.exit('no runtime DLLs found for ' + cpu)

with open(os.path.join(dst, 'VS_VERSION'), 'w') as f:
    f.write('2026\n')

# SetEnv.<cpu>.json, the same content GenerateSetEnvCmd() writes.
vt = vc_tools.split('/')
env = collections.OrderedDict([
    ('VSINSTALLDIR', [['.\\']]),
    ('VCINSTALLDIR', [['VC\\']]),
    ('INCLUDE', [['Windows Kits', '10', 'Include', sdk_ver, d]
                 for d in ('um', 'shared', 'winrt', 'ucrt')] +
                [vt + ['include'], vt + ['atlmfc', 'include']]),
    ('LIBPATH', [vt + ['lib', 'x86', 'store', 'references'],
                 ['Windows Kits', '10', 'UnionMetadata', sdk_ver]]),
    ('VCToolsInstallDir', [vt[:-1] + [vt[-1] + '\\']]),
])


def per_cpu(cpu):
    path = [['Windows Kits', '10', 'bin', sdk_ver, 'x64'],
            vt + ['bin', 'HostX64', cpu]]
    if cpu != 'x64':
        path.append(vt + ['bin', 'HostX64', 'x64'])
    return collections.OrderedDict([
        ('PATH', path),
        ('LIB', [vt + ['lib', cpu],
                 ['Windows Kits', '10', 'Lib', sdk_ver, 'um', cpu],
                 ['Windows Kits', '10', 'Lib', sdk_ver, 'ucrt', cpu],
                 vt + ['atlmfc', 'lib', cpu]])])


for cpu in ('x86', 'x64'):
    with open(os.path.join(dst, kits, 'bin', 'SetEnv.%s.json' % cpu), 'w') as f:
        json.dump({'env': collections.OrderedDict(
            list(env.items()) + list(per_cpu(cpu).items()))}, f)

data = {'path': dst, 'version': '2026',
        'win_sdk': os.path.join(dst, 'Windows Kits', '10'),
        'wdk': os.path.join(dst, 'wdk'),
        'runtime_dirs': [os.path.join(dst, d)
                         for d in ('sys64', 'sys32', 'sysarm64')]}
with open(os.path.join(chromium_src, 'build', 'win_toolchain.json'), 'w') as f:
    json.dump(data, f, indent=2)
print('Windows toolchain ready: MSVC %s, SDK %s' % (vc_ver, sdk_ver))
