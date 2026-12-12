# Save Garage - Copyright (C) 2026 NotHGM - GNU GPL v3 with the additional terms in NOTICE; see LICENSE.
"""1.60.0, supportvip-160: VIP under the tips. The Support dialog (panel) and the Done screen's support card show an "Or
get VIP" block under the tip choices: what VIP on the Save Garage Discord is, its price, that it doesn't speed up
decryption or change any queue, and a Get VIP link to savegarage.dev/vip that opens in the browser like the tips. The
Help answer "How can I support Save Garage?" says so in one line. The send-back question, the Edit-home nudge and when
they come up are unchanged. Every new text is in all 14 languages.

Runs the page's own supportBody and supportCard in Node."""
import json
import re
import shutil
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nodescript  # noqa: E402  node scripts from a file, not -e (GitHub #280)

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / 'ui' / 'app.js').read_text('utf-8')
CSS = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
LANGS = {f.stem: json.loads(f.read_text('utf-8')) for f in sorted((ROOT / 'ui' / 'i18n').glob('*.json'))}
NODE = shutil.which('node')

VIP_URL = 'https://savegarage.dev/vip'
LABEL = 'Or get VIP'
WHAT = 'VIP on the Save Garage Discord: the VIP role with its own icon, GIFs in chat and an exclusive VIP chat. £15, paid once.'
NO_SPEED = 'It’s a way to support Save Garage: it doesn’t speed up decryption or change any queue.'
BUTTON = 'Get VIP'
HELP_LINE = ('You can also get VIP on the Save Garage Discord, £15 paid once, with Get VIP below. It’s a way to support Save '
             'Garage: it doesn’t speed up decryption or change any queue.')
NEW_TEXTS = (LABEL, WHAT, NO_SPEED, BUTTON, HELP_LINE)


def cut(js, start, end):
    i = js.index(start)
    return js[i:js.index(end, i)]


CODE = cut(APP, '  const SUPPORT_URL = ', '  // the dialog is in the page only while it is open')
HARNESS = r"""
const S = {state: {version: '1.60.0'}};
const ic = (id, flip) => `<svg class="icon" aria-hidden="true"><use href="#i-${id}"/></svg>`;
const running = () => false;
%s
console.log(JSON.stringify({panel: supportBody('panel'), ask: supportBody('ask'), card: supportCard()}));
"""


def render():
    r = nodescript.run([NODE, '-e', HARNESS % CODE], capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise AssertionError(r.stderr or r.stdout)
    return json.loads(r.stdout.strip().splitlines()[-1])


def vip_block(html):
    i = html.index('<div class="vip-pick"')
    return html[i:html.index('</div></div>', i) + len('</div></div>')]


@unittest.skipUnless(NODE, 'Node.js is not installed')
class Rendered(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = render()

    def check_block(self, html, label_id):
        self.assertEqual(html.count('class="vip-pick"'), 1)
        self.assertLess(html.index('class="tip-pick"'), html.index('class="vip-pick"'))     # under the tips
        b = vip_block(html)
        self.assertIn(f'role="group" aria-labelledby="{label_id}"', b)
        self.assertIn(f'<p class="tip-label" id="{label_id}">{LABEL}</p>', b)
        self.assertIn(f'<p class="vip-text">{WHAT}</p>', b)
        self.assertIn(f'<p class="vip-text">{NO_SPEED}</p>', b)
        links = re.findall(r'<a [^>]*>', b)
        self.assertEqual(len(links), 1)
        a = links[0]
        self.assertIn(f'href="{VIP_URL}"', a)
        self.assertIn('target="_blank" rel="noopener noreferrer"', a)                     # the browser, like the tips
        self.assertIn('data-act="vip"', a)
        self.assertIn(f'{BUTTON}</a>', b)
        self.assertEqual(re.findall(r'https?://[^"\s<]+', b), [VIP_URL])                 # savegarage.dev only
        self.assertNotRegex(b, r'(?i)garlic|priority|faster|skip')
        self.assertNotIn('—', b)

    def test_the_support_dialog_shows_vip_under_the_tips(self):
        self.check_block(self.out['panel'], 'vip-label-dialog')

    def test_the_done_card_shows_vip_under_the_tips(self):
        self.check_block(self.out['card'], 'vip-label-card')

    def test_the_send_back_question_is_unchanged(self):
        self.assertNotIn('vip', self.out['ask'].lower())
        self.assertIn('data-act="support-open"', self.out['ask'])


class Source(unittest.TestCase):
    def test_help_answer_mentions_vip_in_one_line(self):
        help_tips = cut(APP, "      ['tips', 'How can I support Save Garage?',", ']]]];')
        self.assertEqual(help_tips.count(HELP_LINE), 1)
        self.assertIn(f'href="{VIP_URL}" target="_blank" rel="noopener noreferrer" data-act="vip"', help_tips)
        self.assertIn(f'{BUTTON}</a>', help_tips)

    def test_the_vip_link_counts_as_following_a_tip(self):
        self.assertIn("if (a === 'tip' || a === 'vip') {", APP)
        h = cut(APP, "if (a === 'tip' || a === 'vip') {", "if (b.tagName === 'A') return;")
        self.assertIn('supportSeen();', h)
        self.assertIn("if (b.closest('dialog')) setTimeout(supportClose);", h)

    def test_the_nudge_and_the_question_keep_their_timing(self):
        self.assertIn("const supportNudgeShow = () => { const v = S.state?.version, p = prefs(); return !!(v && p && "
                      "!firstRun() && !running() && p.nudged !== v && p.asked !== v); };", APP)
        self.assertIn('const SUPPORT_WAIT = 3800;', APP)
        self.assertNotIn('vip', cut(APP, '  const supportNudge = () =>', '  function supportBody(mode)').lower())

    def test_styles(self):
        for sel in ('.vip-pick {', '.vip-pick > * {', '.vip-text {'):
            self.assertIn(sel, CSS)

    def test_no_em_dash_and_no_other_service_in_the_new_texts(self):
        for t in NEW_TEXTS:
            self.assertNotIn('—', t)
            self.assertNotRegex(t, r'(?i)garlic|priority')


class Translations(unittest.TestCase):
    def test_every_language_has_every_new_text(self):
        self.assertEqual(len(LANGS), 14)
        for code, d in LANGS.items():
            for k in NEW_TEXTS:
                with self.subTest(lang=code, key=k[:30]):
                    v = d.get(k)
                    self.assertTrue(v and v.strip())
                    self.assertNotEqual(v, k)                                            # translated, not English
                    if 'VIP' in k:
                        self.assertIn('VIP', v)
                    self.assertEqual('£15' in v, '£15' in k)                              # the price as it is
                    if 'Save Garage' in k:
                        self.assertIn('Save Garage', v)
                    if 'Discord' in k:
                        self.assertIn('Discord', v)
                    self.assertNotIn('—', v)
                    self.assertNotIn('–', v)
                    self.assertNotRegex(v, r'(?i)garlic|priority|https?:')


if __name__ == '__main__':
    unittest.main()
