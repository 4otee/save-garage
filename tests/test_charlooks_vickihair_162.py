"""Vicki's hair comes out black (1.62.0, vickihair-162; Discord thread 1581871338828603516, dari.anis and "a lot of
us": with the Vicki look on Lucia "her hair doesn't come out right either, just stays black").

The render-cache entry of Vicki's bun 49ac91c5 that the Vicki look writes is the full-body Vicki save's own (CW), and it
carries the hair data's tints, Tint0/Tint1/Tint2 = 0 (hash database: c4d75d79, f4fb3dec, ab5d2a85): a fixed tint,
whatever hair colour kit the look records hold (her Light Blonde 18661102, or the Barber's colour since 1.61.0).
Every other hair of a working look save carries 255 there (Mandy's 4f8b73eb, Valentina's 999e33c4, Sexyy Red's
ac692b37), and Sexyy Red's hair is 0 in the game's data: the game wrote 255 beside her colour kit. So the Vicki look
writes the bun's entry with 255 (charlooks.HAIR_TINT), and a Barber hair colour on a save written before fixes an
entry still at 0 (barber.py HAIR FROM A CHARACTER LOOK). The look's row says what to expect (LOOK_NOTES).
Synthetic saves (test_charlooks_157, test_mandysave_157) and, where it is on this machine, the working Vicki save."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import json
import os
import re
import unittest

import synth  # noqa: F401  (puts engine/ on the path)
import barber as B
import charlooks as L
import charlooksworn as CW
import featurelib as fl
import test_charlooks_157 as TC

ROOT = pathlib.Path(__file__).resolve().parents[1]
LANGS = ('ar', 'de', 'es', 'fr', 'it', 'ja', 'ko', 'nl', 'pl', 'pt-BR', 'ru', 'tr', 'zh-CN', 'zh-TW')
VICKI_SAVE = '/home/helm/projects/gta-6-save/saves/Vicky full body'      # the working full-body Vicki save
BUN, LIGHT_BLONDE = '49ac91c5', '18661102'
COLOUR = 'afa8b4c2'                                       # Lucia's barber 'Intense Dark Brown'
TINTS = re.compile(rb'"\$0xc4d75d79":(\d+),"\$0xf4fb3dec":(\d+),"\$0xab5d2a85":(\d+),')


def entries(b, who='lucia'):
    """{kit: raw entry bytes} of the character's render cache."""
    st = L.worn_state(fl.Save(b).text(L.LOOKS), who)
    return {L._kitid(e): e for e in st['cache'][1]} if st['cache'] else {}


def tints(e):
    return tuple(int(x) for x in TINTS.search(e).groups())


def old_way(b):
    """The save as 1.57.0 to 1.61.x wrote the Vicki look: the bun's entry with the working save's tints (0)."""
    s = fl.Save(b)
    t = s.text(L.LOOKS)
    new, old = L.CW_CACHE[BUN], CW.LOOKS['vicki']['cache'][BUN].encode()
    assert t.count(new) == 1
    s.set_text(L.LOOKS, t.replace(new, old))
    return s.build()


class Tints(unittest.TestCase):
    def test_working_saves_hair_tints(self):
        """The working saves' own entries: Vicki's bun alone has the fixed tint 0; Mandy's, Valentina's and Sexyy Red's
        hair 255."""
        for pid, d in CW.LOOKS.items():
            for k, e in d['cache'].items():
                if L.ROLES.get(k) == 'hair':
                    self.assertEqual(tints(e.encode()), (0, 0, 0) if k == BUN else (255, 255, 255), (pid, k))

    def test_bun_entry_takes_the_colour_kit(self):
        """The entry the Vicki look writes is the working save's, byte for byte, but for 255 in its three tints."""
        e, raw = L.CW_CACHE[BUN], CW.LOOKS['vicki']['cache'][BUN].encode()
        self.assertEqual(tints(e), (255, 255, 255))
        self.assertEqual(e.replace(b':255,', b':0,'), raw)
        self.assertEqual(L.ALL_CACHE[BUN], e)
        self.assertEqual(json.loads(e)['$0xa41d353b'], 0)
        for k, v in L.CW_CACHE.items():                        # every other entry: the working saves' own bytes
            if k != BUN:
                self.assertEqual(v, next(d['cache'][k] for d in CW.LOOKS.values() if k in d['cache']).encode(), k)

    def test_vicki_write(self):
        """The Vicki look's write: the bun worn, its entry with 255, Light Blonde in the look records."""
        out, log = TC.go(TC.save(), preset='vicki')
        self.assertTrue(log[0]['cache'])
        self.assertEqual(tints(entries(out)[BUN]), (255, 255, 255))
        self.assertIn(LIGHT_BLONDE, [k for k, _ in TC.kits(out, 'lucia', TC.LOOK)])

    def test_written_before(self):
        """A save written the old way (tint 0): writing Vicki again changes the bun's entry only; Lucia's own look
        back takes it out as before."""
        b, _ = TC.go(TC.save(), preset='vicki')
        old = old_way(b)
        self.assertEqual(tints(entries(old)[BUN]), (0, 0, 0))
        out, log = TC.go(old, preset='vicki')
        self.assertEqual(out, b)
        self.assertTrue(log[0]['cache'])
        own, _ = TC.go(old, preset='own')
        self.assertNotIn(BUN, entries(own))
        self.assertEqual(TC.go(out, preset='vicki'), (out, []))

    def test_barber_colour_on_a_save_written_before(self):
        """The Barber's hair colour on the old write: the colour in place of Light Blonde and the bun's entry 255;
        the same edit again changes nothing. Nothing else in the cache changes."""
        b, _ = TC.go(TC.save(), preset='vicki')
        old = old_way(b)
        out, log = B.apply(old, {'lucia': {'colour': COLOUR}})
        self.assertEqual(B.read(out)['characters'][0]['current']['colour']['id'], COLOUR)
        e0, e1 = entries(old), entries(out)
        self.assertEqual(tints(e1[BUN]), (255, 255, 255))
        self.assertEqual(log[0]['hairTint'], [BUN])
        self.assertEqual({k: v for k, v in e1.items() if k != BUN}, {k: v for k, v in e0.items() if k != BUN})
        self.assertEqual(list(e1), list(e0))
        self.assertEqual(B.apply(out, {'lucia': {'colour': COLOUR}}), (out, []))
        # on the new write the entry is right already: the Barber leaves the cache as it is
        out2, log2 = B.apply(b, {'lucia': {'colour': COLOUR}})
        self.assertEqual(entries(out2), entries(b))
        self.assertNotIn('hairTint', log2[0])

    def test_other_looks_unchanged(self):
        """Mandy's write: no entry changed (her hair is 255 in her working save already)."""
        out, _ = TC.go(TC.save(), preset='mandy')
        for k, e in entries(out).items():
            if k in CW.LOOKS['mandy']['cache']:
                self.assertEqual(e, CW.LOOKS['mandy']['cache'][k].encode(), k)

    @unittest.skipUnless(os.path.exists(VICKI_SAVE), 'the working Vicki save is not on this machine')
    def test_working_vicki_save(self):
        """The working Vicki save holds the bun's entry at 0. The Barber's colour sets it to 255 (only those three
        numbers change in the cache); writing the Vicki look again on it changes the bun's entry alone."""
        b = pathlib.Path(VICKI_SAVE).read_bytes()
        e0 = entries(b)
        self.assertEqual(tints(e0[BUN]), (0, 0, 0))
        out, log = B.apply(b, {'lucia': {'colour': COLOUR}})
        e1 = entries(out)
        self.assertEqual(log[0]['hairTint'], [BUN])
        self.assertEqual(e1[BUN], L.CW_CACHE[BUN])
        self.assertEqual([k for k in e0 if e0[k] != e1[k]], [BUN])
        out2, log2 = TC.go(b, preset='vicki')
        e2 = entries(out2)
        self.assertEqual(e2[BUN], L.CW_CACHE[BUN])
        self.assertEqual(sorted(k for k in e0 if e0[k] != e2.get(k)), [BUN])


class Note(unittest.TestCase):
    def test_note(self):
        """The Vicki look's row says her hair takes the look's colour and the Barber changes it; no dash."""
        note = L.LOOK_NOTES[('lucia', 'vicki')]['note']
        e = next(p for p in L.read(TC.save())['presets']['lucia'] if p['id'] == 'vicki')
        self.assertEqual(e['lookNote'], note)
        self.assertTrue(e['confirmed'])
        for s in ('Vicki', 'Light Blonde', 'black', 'Barber', 'not tested'):
            self.assertIn(s, note)
        self.assertNotIn(chr(0x2014), note)
        self.assertNotIn(chr(0x2013), note)
        self.assertEqual(L.LOOK_NOTES[('lucia', 'vicki')]['tattoos'], frozenset())

    def test_i18n(self):
        note = L.LOOK_NOTES[('lucia', 'vicki')]['note']
        for code in LANGS:
            d = json.loads((ROOT / 'ui' / 'i18n' / f'{code}.json').read_text(encoding='utf-8'))
            v = d.get(note)
            self.assertTrue(v, code)
            self.assertNotIn(chr(0x2014), v, code)
            self.assertNotIn(chr(0x2013), v, code)
            self.assertIn('Vicki', v, code)


class Skin(unittest.TestCase):
    """1.63.0 (vicki1to1; dari.anis): the full-body Vicki save (SARC0007) writes Vicki's own upper-body skin 0e906361
    and holds NO c4a50ff5 (Lucia's own upper-body skin, a KEEP_KIT); her upper-body tattoos are drawn on that skin. The
    Vicki look now matches the save: it drops the c4a50ff5 keep so Vicki's skin and its tattoos carry. The Mandy save
    keeps c4a50ff5, so Mandy and every other look are unchanged."""
    def test_dropped_keep_is_vicki_only(self):
        self.assertEqual(L.dropped_keep('lucia', {'id': 'vicki'}), frozenset({'c4a50ff5'}))
        self.assertEqual(L.dropped_keep('lucia', {'id': 'mandy'}), frozenset())
        self.assertEqual(L.dropped_keep('lucia', {'id': 'andrea'}), frozenset())
        self.assertIn('c4a50ff5', L.KEEP_KITS)                       # Lucia's own upper-body skin, kept by other looks

    def test_look_group_moves_c4a50ff5_for_vicki_only(self):
        pv, pm = L.PRESETS[('lucia', 'vicki')], L.PRESETS[('lucia', 'mandy')]
        self.assertTrue(pv['confirmed'] and pm['confirmed'])
        self.assertEqual(L.look_group('lucia', 'c4a50ff5', pv), 'body')   # Vicki: written over by her own 0e906361
        self.assertIsNone(L.look_group('lucia', 'c4a50ff5', pm))          # Mandy: kept, as its working save keeps it
        for p in (pv, pm):                                                # the two strand colours stay for both
            self.assertIsNone(L.look_group('lucia', '776b20b8', p))
            self.assertIsNone(L.look_group('lucia', '72c83830', p))

    def test_vicki_write_carries_her_skin_and_tattoo(self):
        """On a synthetic Lucia with her own skin: picking Vicki drops c4a50ff5 and brings Vicki's own upper and lower
        body skin, her tattoo and her skin overlays. Mandy keeps Lucia's upper-body skin."""
        b = TC.save()
        self.assertIn('c4a50ff5', [k for k, _ in TC.kits(b, 'lucia', TC.LOOK)])     # the base has Lucia's own
        out, _ = TC.go(b, preset='vicki')
        new = [k for k, _ in TC.kits(out, 'lucia', TC.LOOK)]
        self.assertNotIn('c4a50ff5', new)                                           # Lucia's upper-body skin gone
        for k in ('0e906361', '322b75c7', '4ddc4266', 'c05b9e31', '85de0416'):      # Vicki's skin, feet, tattoo, overlays
            self.assertIn(k, new, k)
        m, _ = TC.go(b, preset='mandy')
        self.assertIn('c4a50ff5', [k for k, _ in TC.kits(m, 'lucia', TC.LOOK)])     # Mandy keeps it

    @unittest.skipUnless(os.path.exists(VICKI_SAVE), 'the working Vicki save is not on this machine')
    def test_working_vicki_save_has_no_c4a50ff5(self):
        """The ground truth: the full-body Vicki save holds Vicki's own 0e906361 and no c4a50ff5 anywhere."""
        t = fl.Save(pathlib.Path(VICKI_SAVE).read_bytes()).text(L.LOOKS)
        s = bytes(t).decode('latin1')
        self.assertEqual(s.count('c4a50ff5'), 0)
        self.assertGreater(s.count('0e906361'), 0)


if __name__ == '__main__':
    unittest.main()
