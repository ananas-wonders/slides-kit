#!/usr/bin/env python3
"""Make a clean copy of a deck that is safe to send and pleasant to read.

  python scripts/share.py my-deck                  -> my-deck/out/my-deck-share.html
  python scripts/share.py my-deck/out/deck.html    -> a share copy next to it
  python scripts/share.py my-deck --backup --no-names
  python scripts/share.py my-deck --with-notes     -> a handout with the notes under each slide

Speaker notes, questions and answers, handover lines, timing, optional marks,
unused facts, fact details, private x_ fields, comments, file paths and hidden
photo data are left out. The command prints what was left out and what is
still inside that a person might not expect.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kit.errors import run  # noqa: E402
from kit.reader import share  # noqa: E402


def main():
    a = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('deck')
    a.add_argument('-o', '--out')
    a.add_argument('--style')
    a.add_argument('--backup', action='store_true',
                   help='include backup slides')
    a.add_argument('--no-names', action='store_true',
                   help='leave the cover names out')
    a.add_argument('--with-notes', action='store_true',
                   help='make a handout with the speaker notes under each slide')
    args = a.parse_args()
    out, report = share(args.deck, args.out, args.style, args.backup,
                        args.no_names, args.with_notes)
    print(report, end='')


if __name__ == '__main__':
    run(main)
