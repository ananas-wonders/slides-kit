#!/usr/bin/env python3
"""Run the slides-kit tests in parallel.

  python tests/run.py [--quick] [--only TEXT] [--jobs N] [--list]

Finds every test_*.py under tests/ (standard unittest), unit first as fast jobs.
Each test file runs in its own process, and a browser file that sets
`PARALLEL = True` (deck plays, fixture checks) runs each test method in its own
process too. Unit tests need only the standard library; browser tests are
skipped with a clear line when Playwright is not installed.

  --quick     all unit tests, water-week in every style, and one browser
              check per file (its quick sample, quick deck play or first
              method not marked _slow)
  --only TEXT run only tests whose file or test name contains TEXT
  --jobs N    run N jobs at once (default: the processors, at most 8)
  --list      print what would run, without running it
"""
import argparse
import concurrent.futures
import importlib.util
import io
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
KIT = TESTS.parent
RUN = Path(__file__).resolve()
HAS_PLAYWRIGHT = importlib.util.find_spec('playwright') is not None
WORKER_TIMEOUT = 900


def _attr(test, name):
    fn = getattr(type(test), test._testMethodName, None)
    return getattr(fn, name, None) if fn else None


def _iter_tests(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from _iter_tests(item)
        else:
            yield item


class WorkerResult(unittest.TestResult):
    def __init__(self, stream=None, descriptions=None, verbosity=None, rel=''):
        super().__init__(stream, descriptions, verbosity)
        self.rel = rel

    def _label(self, test):
        return f'{self.rel}::{test.id()}'

    def _reason(self, err, test):
        text = self._exc_info_to_string(err, test)
        for line in text.rstrip().splitlines():
            print('      ' + line, flush=True)

    def addSuccess(self, test):
        print(f'ok    {self._label(test)}', flush=True)

    def addFailure(self, test, err):
        super().addFailure(test, err)
        print(f'FAIL  {self._label(test)}', flush=True)
        self._reason(err, test)

    def addError(self, test, err):
        super().addError(test, err)
        print(f'ERROR {self._label(test)}', flush=True)
        self._reason(err, test)

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        print(f'skip  {self._label(test)}: {reason}', flush=True)

    def addSubTest(self, test, subtest, err):
        if err is None:
            return
        super().addSubTest(test, subtest, err)
        failure = getattr(test, 'failureException', AssertionError)
        kind = 'FAIL ' if issubclass(err[0], failure) else 'ERROR'
        print(f'{kind} {self.rel}::{subtest.id()}', flush=True)
        self._reason(err, subtest)

    def addExpectedFailure(self, test, err):
        super().addExpectedFailure(test, err)
        owner = _attr(test, '_expected_file')
        print(f'xfail {self._label(test)}' + (f' ({owner})' if owner else ''), flush=True)

    def addUnexpectedSuccess(self, test):
        super().addUnexpectedSuccess(test)
        owner = _attr(test, '_expected_file')
        note = f'; fix {owner} and remove the expected failure marker' if owner else ''
        print(f'XPASS {self._label(test)}{note}', flush=True)


def _load_module(rel):
    path = TESTS / rel
    for p in (TESTS, KIT, KIT / 'scripts'):
        if str(p) not in sys.path:
            sys.path.insert(0, str(p))
    name = path.stem.replace('-', '_')
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _skipped_in_quick(test):
    if _attr(test, '_slow'):
        return True
    return bool(_attr(test, '_play_deck')) and not _attr(test, '_quick_play')


def worker_main(args):
    if not args:
        print('ERROR worker: missing test file', flush=True)
        return 1
    rel = args[0]
    listing = '--list' in args
    test_id = args[args.index('--test-id') + 1] if '--test-id' in args else None
    text = args[args.index('--filter') + 1] if '--filter' in args else None
    quick = '--quick' in args
    try:
        mod = _load_module(rel)
        suite = unittest.TestLoader().loadTestsFromModule(mod)
        tests = list(_iter_tests(suite))
    except Exception:
        import traceback
        print(f'ERROR {rel}', flush=True)
        for line in traceback.format_exc().rstrip().splitlines():
            print('      ' + line, flush=True)
        return 1
    if listing:
        parallel = bool(getattr(mod, 'PARALLEL', False))
        for test in tests:
            row = {
                'id': test.id(),
                'deck': _attr(test, '_play_deck'),
                'style': _attr(test, '_play_style'),
                'quick': bool(_attr(test, '_quick_play')),
                'slow': bool(_attr(test, '_slow')),
                'lane': _attr(test, '_expected_file'),
                'parallel': parallel,
            }
            print(json.dumps(row), flush=True)
        return 0
    if test_id:
        chosen = [t for t in tests if t.id() == test_id]
        if not chosen:
            print(f'ERROR {rel}::{test_id}', flush=True)
            print('      test id not found', flush=True)
            return 1
        tests = chosen
    else:
        if text:
            tests = [t for t in tests
                     if text.lower() in f'{rel}::{t.id()}'.lower()]
        if quick:
            tests = [t for t in tests if not _skipped_in_quick(t)]
    runner = unittest.TextTestRunner(
        stream=io.StringIO(), verbosity=0,
        resultclass=lambda stream, descriptions, verbosity: WorkerResult(
            stream, descriptions, verbosity, rel))
    result = runner.run(unittest.TestSuite(tests))
    bad = result.failures or result.errors or result.unexpectedSuccesses
    return 1 if bad else 0


def discover_files():
    found = []
    for path in sorted(TESTS.rglob('test_*.py')):
        if '__pycache__' in path.parts:
            continue
        rel = path.relative_to(TESTS).as_posix()
        folder = rel.split('/')[0] if '/' in rel else 'browser'
        found.append((rel, path, folder))
    return found


def list_file(rel):
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    try:
        p = subprocess.run(
            [sys.executable, str(RUN), '--worker', rel, '--list'],
            capture_output=True, text=True, timeout=120, env=env)
    except subprocess.TimeoutExpired:
        return None, f'timed out while listing {rel}'
    if p.returncode != 0:
        return None, (p.stdout + p.stderr).strip()
    items = []
    for line in p.stdout.splitlines():
        line = line.strip()
        if line.startswith('{'):
            try:
                items.append(json.loads(line))
            except json.JSONDecodeError:
                return None, f'bad list line: {line}'
    return items, None


def wanted(rel, meta, only, quick):
    label = f"{rel}::{meta['id']}"
    if only and only.lower() not in label.lower():
        return False
    if quick:
        if rel.startswith('unit/'):
            return True
        if meta.get('deck'):
            return bool(meta.get('quick'))
        return not meta.get('slow')
    return True


def cost(job):
    """Rough seconds, so the longest jobs start first and nothing waits at the end."""
    if job.get('slow'):
        return 120
    if job.get('deck'):
        return 45
    if job.get('test_id'):
        return 10
    if job['rel'].startswith('unit/'):
        return 2
    return 6 * job.get('tests', 1) + 4


def run_job(job):
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    cmd = [sys.executable, str(RUN), '--worker', job['rel']]
    if job.get('test_id'):
        cmd += ['--test-id', job['test_id']]
    if job.get('filter'):
        cmd += ['--filter', job['filter']]
    if job.get('quick'):
        cmd += ['--quick']
    try:
        p = subprocess.run(cmd, capture_output=True, text=True,
                           timeout=WORKER_TIMEOUT, env=env)
    except subprocess.TimeoutExpired:
        msg = f'FAIL  {job["label"]}\n      timed out after {WORKER_TIMEOUT} seconds'
        return job, msg, 1
    out = p.stdout or ''
    if (p.stderr or '').strip():
        out += ('' if not out or out.endswith('\n') else '\n') + p.stderr
    if p.returncode != 0 and not out.strip():
        out = f'ERROR {job["label"]}\n      worker exited {p.returncode} with no output'
    return job, out.rstrip('\n'), p.returncode


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ['--worker']:
        return worker_main(argv[1:])
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--quick', action='store_true')
    parser.add_argument('--only', metavar='TEXT')
    parser.add_argument('--jobs', type=int)
    parser.add_argument('--list', action='store_true')
    args = parser.parse_args(argv)
    cpus = os.cpu_count() or 1
    jobs_n = args.jobs if args.jobs is not None else max(1, min(8, cpus))
    if jobs_n < 1:
        parser.error('--jobs must be at least 1')

    files = discover_files()
    skipped = []
    jobs = []
    errors = []
    listed = {}
    browser_rels = [rel for rel, _, folder in files if folder != 'unit']
    if not HAS_PLAYWRIGHT:
        for rel in browser_rels:
            if not args.only or args.only.lower() in rel.lower():
                skipped.append(f'skip  {rel} (Playwright is not installed)')
    to_list = [(rel, folder) for rel, _, folder in files
               if folder == 'unit' or HAS_PLAYWRIGHT]
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs_n) as pool:
        listed_pairs = list(pool.map(lambda rf: (rf, list_file(rf[0])), to_list))
    for (rel, folder), (items, err) in listed_pairs:
        if err:
            if args.only and args.only.lower() not in rel.lower():
                continue
            if err.startswith('ERROR '):
                errors.append(err)
            else:
                errors.append(f'ERROR {rel}\n      ' + err.replace('\n', '\n      '))
            continue
        if not items:
            continue
        listed[rel] = items
        parallel = bool(items[0].get('parallel'))
        chosen = [m for m in items if wanted(rel, m, args.only, args.quick)]
        if not chosen:
            continue
        if parallel:
            if args.quick and not any(m.get('deck') for m in chosen):
                chosen = chosen[:1]
            for meta in chosen:
                jobs.append({
                    'rel': rel, 'test_id': meta['id'],
                    'label': f"{rel}::{meta['id']}",
                    'deck': meta.get('deck'), 'style': meta.get('style'),
                    'slow': meta.get('slow'), 'lane': meta.get('lane'),
                })
        elif args.quick and folder != 'unit':
            meta = chosen[0]
            jobs.append({
                'rel': rel, 'test_id': meta['id'], 'label': rel,
                'deck': meta.get('deck'), 'style': meta.get('style'),
                'slow': meta.get('slow'), 'lane': meta.get('lane'),
            })
        else:
            jobs.append({
                'rel': rel, 'test_id': None, 'label': rel,
                'filter': args.only,
                'quick': False,
                'slow': any(m.get('slow') for m in chosen) and len(chosen) == 1,
                'tests': len(chosen),
            })

    if args.list:
        for line in skipped:
            print(line)
        for job in sorted(jobs, key=lambda j: (-cost(j), j['label'])):
            if job.get('test_id'):
                print(f"{job['rel']}::{job['test_id']}")
            else:
                for meta in listed[job['rel']]:
                    if wanted(job['rel'], meta, args.only, args.quick):
                        print(f"{job['rel']}::{meta['id']}")
        for err in errors:
            print(err)
        return 1 if errors else 0

    only_matched_skipped = bool(args.only) and any(
        args.only.lower() in rel.lower() for rel in browser_rels)
    if not jobs and not only_matched_skipped:
        if args.only:
            print(f'No tests match --only {args.only!r}')
            return 1
        if errors:
            print('\n'.join(errors))
            return 1

    failed = []
    for line in skipped:
        print(line, flush=True)
    for err in errors:
        print(err, flush=True)
        failed.append(err.splitlines()[0])
    order = sorted(jobs, key=lambda j: (-cost(j), j['label']))
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs_n) as pool:
        futures = [pool.submit(run_job, job) for job in order]
        for fut in concurrent.futures.as_completed(futures):
            job, out, code = fut.result()
            if out:
                print(out, flush=True)
            if code != 0:
                failed.append(job['label'])
    if failed:
        print(f'\n{len(failed)} failed:')
        for label in failed:
            print(f'  {label}')
        return 1
    print('\nAll passed')
    return 0


if __name__ == '__main__':
    sys.exit(main())
