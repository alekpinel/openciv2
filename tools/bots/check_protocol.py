#!/usr/bin/env python3
"""Check a recorded bot session against docs/bot-protocol.schema.json.

    CIV2BOT_RECORD=run/session.jsonl CIV2_BOT=... (a bot using civ2bot.py)
    python3 tools/bots/check_protocol.py run/session.jsonl

Each line is {"from": "game" | "bot", "message": ...}: the game's messages
are checked as GameMessage, the bot's as BotMessage.  Prints a summary (the
questions' sections and asks seen) and exits 1 on the first message that
does not match.  Needs the jsonschema module (pip install jsonschema).
"""
import collections
import json
import os
import sys

try:
    import jsonschema
except ImportError:
    print('check_protocol: no jsonschema module (pip install jsonschema)', file=sys.stderr)
    sys.exit(2)

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
SCHEMA = json.load(open(os.path.join(ROOT, 'docs', 'bot-protocol.schema.json')))


def validator(name):
    s = dict(SCHEMA)
    s.pop('oneOf', None)
    s['$ref'] = '#/$defs/' + name
    return jsonschema.Draft202012Validator(s)


def main(path):
    game, bot = validator('GameMessage'), validator('BotMessage')
    types, sections, asks = collections.Counter(), collections.Counter(), collections.Counter()
    n = 0
    for line_no, line in enumerate(open(path), 1):
        rec = json.loads(line)
        if rec['from'] == 'note':
            continue                    # (the bot's own notes: Bot.note)
        msg = rec['message']
        v = game if rec['from'] == 'game' else bot
        errors = sorted(v.iter_errors(msg), key=lambda e: e.path)
        if errors:
            print('%s:%d: the %s\'s message does not match the schema:' % (path, line_no, rec['from']))
            print('  ', json.dumps(msg)[:400])
            for e in errors[:5]:
                print('   -', '/'.join(str(p) for p in e.path), e.message[:200])
            return 1
        n += 1
        if rec['from'] == 'game':
            types[msg.get('type')] += 1
            if msg.get('type') == 'question':
                sections[msg.get('section', '(none)')] += 1
                if msg.get('ask'):
                    asks[msg['ask']] += 1
    print('%d messages match the schema' % n)
    print('  game messages:', dict(types))
    print('  question sections:', dict(sections.most_common()))
    print('  asks:', dict(asks.most_common()))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
