"""Bird in the Hand garments nobody owns that the save still marks given (engine/storyblock.py, A GARMENT MARKED GIVEN,
1.60.0; Discord, .stype: the soft lock stayed after the clothes were removed, and the Stuck story missions card then
found nothing).

Up to 1.59 the card looked at wardrobe rows only, and its fix took the rows out and left the garments' unlock states at
15 (Save Garage's add raises an owned garment 0 -> 15, as the game does when it hands one out). Every game-written save
holds the listed Bird in the Hand garments at 0 before the mission, so that save is a shape the game never writes, and
the card didn't see it.

The save tests read copies (in memory) of saves on the development machine and are skipped where they aren't:
saves/SARC0002 (an edited Chapter 3 save that holds the Bird in the Hand garments, at state 0) and the owner's
game-written playthrough A. Nothing from a save is kept here."""
import json
import os
import pathlib
import re
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import synth  # noqa: F401,E402  (puts engine on sys.path)

import featurelib as fl  # noqa: E402
import savedit  # noqa: E402
import storyblock as SB  # noqa: E402
import weaponunlocks as WU  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
FEAT = '/home/helm/projects/gta-6-save/research_scratch/features/saves/'
GAME_A = [FEAT + n for n in ('A0', 'A1', 'A2', 'A3', 'A4')]          # game-written, Bird in the Hand still to come
SARC2 = '/home/helm/projects/gta-6-save/saves/SARC0002'


def _load(p):
    with open(p, 'rb') as f:
        return f.read()                      # a copy in memory: the file is never written


def _bird(b):
    return next(m for m in SB.read(b)['missions'] if m['id'] == 'bird')


def _states(b):
    found, _ = WU._lists(fl.Save(b))
    return {h: found[h][2] for w in SB.CHARACTERS for h in SB.ITEMS['bird'][w] if h in found}


def _fixed_as_159(b):
    """What 1.59's fix did: the rows out, the unlock states left as they were."""
    with mock.patch.object(WU, 'lower_garments', lambda bb, ids: (bb, {})):
        out, _ = SB.apply(b, {'missions': ['bird']})
    return out


class Data(unittest.TestCase):
    def test_only_bird_in_the_hand_lowers_states(self):
        self.assertEqual([m['id'] for m in SB.MISSIONS if m.get('marks')], ['bird'])

    def test_unreadable_inventory_is_said_not_hidden(self):
        real = SB._holdings
        with mock.patch.object(SB, '_done', return_value=set()), \
                mock.patch.object(SB, '_holdings', lambda bb: {'lucia': None, 'jason': (set(), set(), {})}):
            r = SB.read(b'')
        self.assertEqual(r['unreadable'], ['lucia'])
        bird = next(m for m in r['missions'] if m['id'] == 'bird')
        self.assertEqual(bird['marked'], {'lucia': [], 'jason': []})        # who holds what can't be told: nothing offered
        self.assertFalse(bird['canFix'])
        self.assertIs(SB._holdings, real)


@unittest.skipUnless(os.path.exists(SARC2), 'saves/SARC0002 is not on this computer')
class MarkedGiven(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        b = _load(SARC2)
        cls.added, _ = WU.apply(b)                                       # as after Save Garage's add: owned 0 -> 15
        cls.old = _fixed_as_159(cls.added)

    def test_the_add_marks_them_given(self):
        st = _states(self.added)
        self.assertEqual(len(st), 16)                                    # Lucia 9, Jason 7 of the 29 are listed
        self.assertEqual(set(st.values()), {15})

    def test_159_fix_left_them_marked_and_the_card_now_sees_it(self):
        self.assertEqual(set(_states(self.old).values()), {15})
        bird = _bird(self.old)
        self.assertEqual(bird['owned'], {'lucia': [], 'jason': []})       # all the 1.59 card looked at
        self.assertEqual({w: len(v) for w, v in bird['marked'].items()}, {'lucia': 9, 'jason': 7})
        self.assertTrue(all(o['state'] == 15 for w in SB.CHARACTERS for o in bird['marked'][w]))
        self.assertTrue(bird['canFix'])

    def test_fix_puts_them_back_to_0_and_nothing_else(self):
        out, log = SB.apply(self.old, {'missions': ['bird']})
        self.assertEqual(set(_states(out).values()), {0})
        self.assertEqual([(x['character'], x['to'], x.get('marked')) for x in log], [('lucia', 9, True), ('jason', 7, True)])
        bird = _bird(out)
        self.assertEqual(bird['marked'], {'lucia': [], 'jason': []})
        self.assertFalse(bird['canFix'])
        s1, s2 = fl.Save(self.old), fl.Save(out)
        changed = {s1.ents[i][0] for i, (x, y) in enumerate(zip(s1.secs, s2.secs)) if x != y}
        self.assertEqual(changed, {0x6df5d2cf, 0x7f587594})               # the unlock lists only, no inventory
        found1, _ = WU._lists(s1)
        found2, _ = WU._lists(s2)
        lowered = {k for k in found1 if found1[k] != found2[k]}
        self.assertEqual(lowered, set(_states(self.old)))                 # exactly the 16 Bird in the Hand garments
        self.assertEqual(SB.apply(out, {'missions': ['bird']}), (out, []))   # a second run changes nothing

    def test_one_fix_takes_rows_and_states_together(self):
        out, log = SB.apply(self.added, {'missions': ['bird']})
        self.assertEqual(set(_states(out).values()), {0})
        self.assertEqual(sorted((x['character'], x['to'], bool(x.get('marked'))) for x in log),
                         [('jason', 7, True), ('jason', 13, False), ('lucia', 9, True), ('lucia', 16, False)])
        bird = _bird(out)
        self.assertFalse(bird['canFix'])
        self.assertEqual(bird['owned'], {'lucia': [], 'jason': []})

    def test_a_worn_garment_keeps_its_row_and_its_state(self):
        real = SB._holdings

        def wearing(bb):
            h = real(bb)
            have, worn, carried = h['lucia']
            h['lucia'] = (have, worn | {0x5071bd4a}, carried)               # Lucia wearing her tactical trousers
            return h
        with mock.patch.object(SB, '_holdings', wearing):
            out, _ = SB.apply(self.added, {'missions': ['bird']})
        st = _states(out)
        self.assertEqual(st.pop(0x5071bd4a), 15)
        self.assertEqual(set(st.values()), {0})

    def test_a_mission_done_is_left_alone(self):
        real = SB._done
        with mock.patch.object(SB, '_done', lambda bb: real(bb) | {0x5f04e6e1}):
            self.assertEqual(SB.apply(self.old, {'missions': ['bird']}), (self.old, []))
            self.assertEqual(_bird(self.old)['marked'], {'lucia': [], 'jason': []})

    def test_through_savedit_as_a_completion_key(self):
        out, log = savedit.apply(self.old, {'completion': {'storyBlock': {'missions': ['bird']}}})
        self.assertEqual(sum(x['to'] for x in log if x.get('mission') == 'bird' and x.get('marked')), 16)
        self.assertEqual(set(_states(out).values()), {0})

    def test_lower_garments_leaves_held_ones(self):
        ids = set(_states(self.added))
        self.assertEqual(WU.lower_garments(self.added, ids), (self.added, {}))   # every one still has its row


@unittest.skipUnless(all(os.path.exists(p) for p in GAME_A), 'playthrough A is not on this computer')
class GameWritten(unittest.TestCase):
    def test_no_save_the_game_wrote_marks_them_before_the_mission(self):
        for p in GAME_A:
            with self.subTest(save=p[-2:]):
                b = _load(p)
                bird = _bird(b)
                self.assertFalse(bird['done'])
                self.assertEqual(bird['marked'], {'lucia': [], 'jason': []})
                self.assertFalse(bird['canFix'])
                self.assertEqual(set(_states(b).values()), {0})


class Page(unittest.TestCase):
    JS = (ROOT / 'ui' / 'app.js').read_text(encoding='utf-8')
    EN = ('Marks {0} of this mission’s clothes as not given yet. Nobody owns them, but the save still says the story gave them out, as it does after they were removed.',
          'Will be marked not given yet. Save edits to apply it. Then play the mission again from its start.',
          'This character’s inventory can’t be read, so its items aren’t checked here:')

    def test_the_card_lists_marked_missions_and_unreadable_inventories(self):
        js = self.JS
        self.assertIn('m.owned?.[w]?.length || m.marked?.[w]?.length', js)
        fix = js[js.index('function storyBlockFix('):js.index('// ---- gang hideout watches')]
        self.assertIn("m.marked?.[w]", fix)
        self.assertIn('C.unreadable', fix)
        for s in self.EN:
            self.assertIn(s.split('{0}')[-1][:40], fix)

    def test_strings_in_all_14_languages(self):
        files = sorted((ROOT / 'ui' / 'i18n').glob('*.json'))
        self.assertEqual(len(files), 14)
        for f in files:
            d = json.loads(f.read_text(encoding='utf-8'))
            for s in self.EN:
                with self.subTest(lang=f.stem, s=s[:40]):
                    self.assertTrue(d.get(s) and d[s] != s and '—' not in d[s])
                    self.assertEqual(sorted(re.findall(r'\{\d+\}', s)), sorted(re.findall(r'\{\d+\}', d[s])))

    def test_no_em_dash_in_the_new_code(self):
        for p in ('engine/storyblock.py', 'engine/weaponunlocks.py'):
            self.assertNotIn('—', (ROOT / p).read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
