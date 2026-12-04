import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

ROOT = Path(__file__).resolve().parents[4]
WORK = ROOT / '.build/skills-cli-1.9'
CLIS = {
    '1.8.1': Path.home() / '.npm/_npx/ac0ed6aa23b37c1e/node_modules/skills/dist/cli.mjs',
    '1.9.0': WORK / 'runtime/node_modules/skills/dist/cli.mjs',
}
RESULTS = {}
STEPS = []
RUN = WORK / 'run-2'
RUN.mkdir(exist_ok=True)


def environment(home):
    home.mkdir(parents=True, exist_ok=True)
    temp = home / 'tmp'
    temp.mkdir(exist_ok=True)
    return {
        'PATH': os.environ['PATH'], 'HOME': str(home), 'TMPDIR': str(temp),
        'XDG_CONFIG_HOME': str(home / 'config'), 'XDG_CACHE_HOME': str(home / 'cache'),
        'XDG_DATA_HOME': str(home / 'data'), 'CODEX_HOME': str(home / 'codex'),
        'DO_NOT_TRACK': '1', 'DISABLE_TELEMETRY': '1', 'SKILLS_CLONE_CONCURRENCY': '1',
        'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': '/dev/null',
        'GIT_AUTHOR_NAME': 'Tanyawat Vittayapalotai',
        'GIT_AUTHOR_EMAIL': 'hamzaabamboo@gmail.com',
        'GIT_COMMITTER_NAME': 'Tanyawat Vittayapalotai',
        'GIT_COMMITTER_EMAIL': 'hamzaabamboo@gmail.com',
        'CI': '1', 'NO_COLOR': '1',
    }


def invoke(args, cwd, env):
    started = time.monotonic()
    p = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True, timeout=45)
    step = {'args': [str(x) for x in args], 'cwd': str(cwd), 'exit': p.returncode,
            'seconds': round(time.monotonic() - started, 3), 'stdout': p.stdout, 'stderr': p.stderr}
    STEPS.append(step)
    (RUN / 'steps.json').write_text(json.dumps(STEPS, indent=2))
    return step


def project(base, name, env):
    p = base / name
    p.mkdir(parents=True)
    invoke(['git', 'init', '-q', '-b', 'main'], p, env)
    return p


def source(base, name, skill, marker):
    p = base / name
    p.mkdir(parents=True)
    (p / 'SKILL.md').write_text(f'---\nname: {skill}\ndescription: Synthetic fixture {marker}\n---\n\n{marker}\nRead [guide](guide.md). Invoke {skill} for the next step.\n')
    (p / 'guide.md').write_text(f'{marker} sibling reference\n')
    return p


def add(cli, cwd, env, src, skill, rename=None):
    args = ['node', str(cli), 'add', str(src), '--skill', skill, '-a', 'claude-code', 'codex', '--yes']
    if rename:
        args += ['--rename', rename]
    return invoke(args, cwd, env)


def lock(p):
    return json.loads((p / 'skills-lock.json').read_text())['skills']


def installed(p, name):
    return p / '.agents/skills' / name


for version, cli in CLIS.items():
    base = RUN / ('cases-' + version)
    base.mkdir()
    env = environment(RUN / ('home-' + version))
    out = {}
    a = source(base, 'source-a', 'prototype', 'A')
    b = source(base, 'source-b', 'prototype', 'B')
    p = project(base, 'rename', env)
    first = add(cli, p, env, a, 'prototype')
    second = add(cli, p, env, b, 'prototype', 'emil-prototype')
    renamed = installed(p, 'emil-prototype')
    data = lock(p)
    out['rename'] = {
        'pass': first['exit'] == second['exit'] == 0 and renamed.is_dir()
                and 'A\n' in (installed(p, 'prototype') / 'SKILL.md').read_text()
                and 'name: emil-prototype' in (renamed / 'SKILL.md').read_text()
                and data.get('emil-prototype', {}).get('skillName') == 'prototype'
                and (renamed / 'guide.md').read_text() == 'B sibling reference\n',
        'exits': [first['exit'], second['exit']],
        'original_prose_retained': renamed.exists() and 'Invoke prototype' in (renamed / 'SKILL.md').read_text(),
    }
    p = project(base, 'symlink', env)
    (p / '.claude').mkdir()
    target = base / 'linked-skills'
    target.mkdir()
    (target / 'sentinel').write_text('preserve\n')
    (p / '.claude/skills').symlink_to(target, target_is_directory=True)
    step = add(cli, p, env, a, 'prototype')
    link = p / '.claude/skills/prototype'
    out['symlink'] = {
        'pass': step['exit'] == 0 and (p / '.claude/skills').is_symlink()
                and link.is_symlink() and link.resolve() == installed(p, 'prototype').resolve()
                and (target / 'sentinel').read_text() == 'preserve\n',
        'exit': step['exit'], 'agent_link': str(link.readlink()) if link.is_symlink() else None,
        'agent_link_exists': link.exists(), 'canonical_exists': installed(p, 'prototype').exists(),
    }
    repo = source(base, 'source.git', 'git-fixture', 'OLD')
    invoke(['git', 'init', '-q', '-b', 'main'], repo, env)
    invoke(['git', 'add', '.'], repo, env)
    invoke(['git', 'commit', '-qm', 'fixture: initial'], repo, env)
    commit = invoke(['git', 'rev-parse', 'HEAD'], repo, env)['stdout'].strip()
    p = project(base, 'provenance', env)
    step = add(cli, p, env, repo.as_uri(), 'git-fixture')
    recorded = lock(p).get('git-fixture', {}).get('commit') if (p / 'skills-lock.json').exists() else None
    (repo / 'SKILL.md').write_text((repo / 'SKILL.md').read_text().replace('OLD', 'NEW'))
    invoke(['git', 'add', '.'], repo, env)
    invoke(['git', 'commit', '-qm', 'fixture: advance'], repo, env)
    new_commit = invoke(['git', 'rev-parse', 'HEAD'], repo, env)['stdout'].strip()
    if installed(p, 'git-fixture').exists():
        shutil.rmtree(installed(p, 'git-fixture'))
    restore = invoke(['node', str(cli), 'install', '--yes'], p, env)
    file = installed(p, 'git-fixture') / 'SKILL.md'
    pinned = file.exists() and 'OLD\n' in file.read_text()
    update = invoke(['node', str(cli), 'update', '--project', '--yes', 'git-fixture'], p, env)
    advanced = file.exists() and 'NEW\n' in file.read_text()
    current = lock(p).get('git-fixture', {}).get('commit') if (p / 'skills-lock.json').exists() else None
    out['provenance'] = {
        'pass': step['exit'] == restore['exit'] == update['exit'] == 0
                and recorded == commit and pinned and advanced and current == new_commit,
        'exits': [step['exit'], restore['exit'], update['exit']],
        'installed_commit_matches': recorded == commit, 'restore_kept_old': pinned,
        'update_advanced': advanced, 'updated_commit_matches': current == new_commit,
    }
    left = source(base, 'left', 'left', 'LEFT')
    right = source(base, 'right', 'right', 'RIGHT')
    contention = []
    for attempt in range(3):
        p = project(base, f'contention-{attempt}', env)
        add(cli, p, env, a, 'prototype')
        processes = []
        started = time.monotonic()
        for src, name in [(left, 'left'), (right, 'right')]:
            args = ['node', str(cli), 'add', str(src), '--skill', name, '-a', 'claude-code', 'codex', '--yes']
            processes.append((args, subprocess.Popen(args, cwd=p, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)))
        exits = []
        for args, process in processes:
            stdout, stderr = process.communicate(timeout=45)
            exits.append(process.returncode)
            STEPS.append({'args': args, 'cwd': str(p), 'exit': process.returncode,
                          'pair_start_to_collection_seconds': round(time.monotonic() - started, 3), 'stdout': stdout, 'stderr': stderr})
        try:
            entries = lock(p)
            parse_error = None
        except json.JSONDecodeError as error:
            entries = {}
            parse_error = str(error)
        passed = exits == [0, 0] and all(n in entries and (installed(p, n) / 'SKILL.md').is_file() for n in ['prototype', 'left', 'right'])
        contention.append({'pass': passed, 'exits': exits, 'lock_keys': sorted(entries), 'parse_error': parse_error})
    out['contention'] = contention
    RESULTS[version] = out
    (RUN / 'results.json').write_text(json.dumps(RESULTS, indent=2))
    (RUN / 'steps.json').write_text(json.dumps(STEPS, indent=2))
    print(json.dumps({version: out}), flush=True)
